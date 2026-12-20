"""Reconcile the workbook and write private, queryable results."""

import json
from pathlib import Path
from time import perf_counter

import duckdb

from app.analytics.workbook import CACHE, FIELDS

EXPECTED = 1_067_371


def audit(folder: Path = CACHE) -> dict:
    """Audit both cached sheets, retaining one classified row per source row."""
    start = perf_counter()
    with duckdb.connect(config={"threads": 2, "memory_limit": "1GB"}) as db:
        db.execute("SET temp_directory = ?", [str(folder / "scratch")])
        files = [str(folder / "source" / f"sheet{i}.parquet") for i in (1, 2)]
        db.read_parquet(files).create_view("raw")
        db.execute(Path(__file__).with_name("prepare.sql").read_text(encoding="utf-8-sig"))

        def records(sql):
            cursor = db.execute(sql)
            keys = [col[0] for col in cursor.description]
            return [dict(zip(keys, row)) for row in cursor.fetchall()]

        report = {}
        report["nulls"] = records("SELECT " + ", ".join(
            f"count(*) FILTER (WHERE coalesce(trim({key}), '')='') AS {key}"
            for key in FIELDS) + " FROM raw")[0]
        report["sheets"] = records("""
            SELECT sheet, count(*) AS n, min(invoice_date) AS first_date,
                   max(invoice_date) AS last_date, sum(amount) AS amount,
                   countif(occurrence>1) AS repeat_lines, countif(cancellation) AS cancellations,
                   countif(quantity<0) AS negative_units, countif(price<0) AS negative_price,
                   countif(price=0) AS free, countif(price!=round(price,2)) AS fractional_pence,
                   countif(outlier) AS extreme, min(quantity) AS min_qty, max(quantity) AS max_qty,
                   min(price) AS min_price, max(price) AS max_price,
                   countif(invoice_date IS NULL) AS invalid_dates,
                   countif(amount IS NULL) AS unpriced
            FROM lines GROUP BY sheet ORDER BY sheet""")
        report["buckets"] = records("""
            SELECT disposition, count(*) AS n, coalesce(sum(amount),0) AS amount,
                   coalesce(sum(amount_pence),0) AS pence
            FROM lines GROUP BY disposition ORDER BY disposition""")
        report["cohorts"] = records("""
            SELECT identified, count(*) AS n, countif(churn_purchase) AS purchase_lines,
                   count(DISTINCT customer_id) FILTER (WHERE churn_purchase) AS buyers,
                   sum(amount) AS net, sum(amount_pence) AS pence
            FROM lines WHERE included GROUP BY identified ORDER BY identified""")
        report["totals"] = records("""
            SELECT count(*) AS n, coalesce(sum(try_cast(qty_text AS BIGINT) *
                   try_cast(price_text AS DECIMAL(20,8))) FILTER
                   (WHERE regexp_full_match(qty_text,'[+-]?[0-9]+')),0) AS raw_amount
            FROM raw""")[0]
        totals = report["totals"]
        totals["expected_delta"] = totals["n"] - EXPECTED
        totals["demo_products"] = db.execute("SELECT count(*) FROM demo").fetchone()[0]
        kept = [r for r in report["buckets"] if r["disposition"] in ("sale","refund")]
        if (sum(r["n"] for r in report["buckets"]) != totals["n"]
                or sum(r["amount"] for r in report["buckets"]) != totals["raw_amount"]
                or sum(r["n"] for r in kept) != sum(r["n"] for r in report["cohorts"])
                or sum(r["amount"] for r in kept) != sum(r["net"] for r in report["cohorts"])
                or sum(r["pence"] for r in kept) != sum(r["pence"] for r in report["cohorts"])):
            raise ValueError("Reconciliation failed")

        for index in (1, 2):
            db.sql(f"SELECT * FROM lines WHERE sheet={index} ORDER BY source_row").write_parquet(
                str(folder / f"lines{index}.parquet"))
        db.sql("SELECT * FROM demo ORDER BY stock_code").write_parquet(
            str(folder / "demo_inventory.parquet"))
        report["audit_seconds"] = round(perf_counter() - start, 2)
        (folder / "quality.json").write_text(json.dumps(report, default=str, indent=2),
                                              encoding="utf-8")
        return report


if __name__ == "__main__":
    print(json.dumps(audit(), default=str, indent=2))
