"""Point-in-time customer features from the two private Step 04 partitions."""

from datetime import date, timedelta
from pathlib import Path

import duckdb
import pyarrow as pa

from app.analytics.workbook import CACHE
from app.services.analytics import inferred_category

FEATURES = (
    "recency_days", "frequency", "monetary_pence", "avg_order_pence", "tenure_days",
    "mean_gap_days", "last_gap_days", "gap_change_days", "recent_pence", "prior_pence",
    "spend_change_pence", "trailing_year_pence", "distinct_products", "category_count",
    "avg_basket_units", "return_lines", "return_rate", "refund_pence", "cancellation_lines",
)


def open_history(folder: Path = CACHE):
    """Use a private in-memory DuckDB connection. The caller owns its lifetime."""
    db = duckdb.connect(config={"threads": 2})
    paths = [str(folder / f"lines{i}.parquet") for i in (1, 2)]
    db.read_parquet(paths).create_view("history")
    return db


def _orders(db):
    """Build one order per buyer and invoice before computing inter-order gaps."""
    db.execute("""
        CREATE OR REPLACE TEMP VIEW orders AS
        WITH purchases AS (
            SELECT customer_id, invoice, min(day) AS purchased
            FROM past WHERE churn_purchase GROUP BY customer_id, invoice
        )
        SELECT *, purchased - lag(purchased) OVER (
            PARTITION BY customer_id ORDER BY purchased, invoice
        ) AS gap_days FROM purchases
    """)


def _past(db, cutoff: date):
    db.execute("""
        CREATE OR REPLACE TEMP TABLE past AS
        SELECT customer_id, invoice, cast(invoice_date AS DATE) AS day, stock_code,
               description, quantity, amount_pence, churn_purchase, cancellation
        FROM history WHERE included AND nullif(trim(customer_id),'') IS NOT NULL
          AND cast(invoice_date AS DATE) <= ?
    """, [cutoff])
    _orders(db)


def inference(db, cutoff: date) -> pa.Table:
    """No label or future-window queries. Eligible buyers have a sale by close of T."""
    _past(db, cutoff)
    # Never use a product catalogue assembled from later descriptions.
    names = [r[0] for r in db.execute(
        "SELECT DISTINCT description FROM past WHERE churn_purchase AND description IS NOT NULL"
    ).fetchall()]
    db.register("category_map", pa.table({
        "description": pa.array(names, type=pa.string()),
        "category": pa.array([inferred_category(n) for n in names], type=pa.string()),
    }))
    table = db.execute("""
        WITH activity AS (
            SELECT customer_id, min(purchased) AS first_day, max(purchased) AS last_day,
                   count(*) AS frequency, avg(gap_days) AS mean_gap_days,
                   first(gap_days ORDER BY purchased DESC, invoice DESC) AS last_gap_days,
                   first(gap_days ORDER BY purchased DESC, invoice DESC)
                       - avg(gap_days) FILTER (WHERE seq>1) AS gap_change_days
            FROM (SELECT *, row_number() OVER (
                    PARTITION BY customer_id ORDER BY purchased DESC, invoice DESC
                  ) AS seq FROM orders)
            GROUP BY customer_id
        ), lines AS (
            SELECT customer_id,
                sum(amount_pence)::BIGINT AS monetary_pence,
                sum(amount_pence) FILTER (WHERE churn_purchase) AS gross,
                sum(quantity) FILTER (WHERE churn_purchase) AS units,
                sum(CASE WHEN day > $1 - 90 THEN amount_pence ELSE 0 END)::BIGINT AS recent_pence,
                sum(CASE WHEN day > $1 - 180 AND day <= $1 - 90
                         THEN amount_pence ELSE 0 END)::BIGINT AS prior_pence,
                sum(CASE WHEN day > $1 - INTERVAL '1 year'
                         THEN amount_pence ELSE 0 END)::BIGINT AS trailing_year_pence,
                count(DISTINCT stock_code) FILTER (WHERE churn_purchase) AS distinct_products,
                count(DISTINCT category) FILTER (
                    WHERE churn_purchase AND category <> 'Unclassified'
                ) AS category_count,
                count(*) FILTER (WHERE quantity<0) AS return_lines,
                count(*) FILTER (WHERE quantity<0) / count(*) AS return_rate,
                sum(CASE WHEN quantity<0 THEN -amount_pence ELSE 0 END)::BIGINT AS refund_pence,
                count(*) FILTER (WHERE cancellation) AS cancellation_lines
            FROM past LEFT JOIN category_map USING(description) GROUP BY customer_id
        )
        SELECT customer_id, $1 AS cutoff, $1 - last_day AS recency_days, frequency,
               monetary_pence, gross / frequency AS avg_order_pence, $1 - first_day AS tenure_days,
               mean_gap_days, last_gap_days, gap_change_days, recent_pence, prior_pence,
               recent_pence-prior_pence AS spend_change_pence, trailing_year_pence,
               distinct_products, category_count, units / frequency AS avg_basket_units,
               return_lines, return_rate, refund_pence, cancellation_lines
        FROM activity JOIN lines USING(customer_id) ORDER BY customer_id
    """, [cutoff]).fetch_arrow_table()
    return table.select(["customer_id", "cutoff", *FEATURES])


def check_horizon(horizon: int):
    if type(horizon) is not int or horizon < 1:
        raise ValueError("Horizon must be a positive number of days.")


def labelled(db, cutoff: date, observed_until: date, horizon: int = 90) -> pa.Table:
    """Exclude a whole snapshot if its follow-up has not ended."""
    check_horizon(horizon)
    end = cutoff + timedelta(days=horizon)
    if end > observed_until:
        raise ValueError("Incomplete follow-up. Use inference for this cutoff.")
    cohort = inference(db, cutoff)
    db.register("cohort", cohort)
    return db.execute("""
        WITH repurchases AS (
            SELECT DISTINCT customer_id FROM history WHERE included AND churn_purchase
              AND cast(invoice_date AS DATE) > ? AND cast(invoice_date AS DATE) <= ?
        )
        SELECT c.*, (r.customer_id IS NULL)::TINYINT AS churn
        FROM cohort c LEFT JOIN repurchases r USING(customer_id) ORDER BY c.customer_id
    """, [cutoff, end]).fetch_arrow_table()


def gap_summary(db, cutoff: date, horizon: int):
    """Describe observed repeat gaps using only the earliest training history."""
    _past(db, cutoff)
    row = db.execute("""
        SELECT count(*), median(gap_days), quantile_cont(gap_days,0.75),
               avg((gap_days <= ?)::INT)
        FROM orders WHERE gap_days IS NOT NULL
    """, [horizon]).fetchone()
    return dict(zip(("gaps", "median_days", "p75_days", "fraction_within_horizon"), row))
