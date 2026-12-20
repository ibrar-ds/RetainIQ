"""Small synthetic Excel files exercise the real streaming and query path."""

from datetime import datetime
from decimal import Decimal

import duckdb
import openpyxl
import pytest

from app.analytics.audit import audit
from app.analytics.charts import plots
from app.analytics.workbook import HEADERS, SHEETS, extract


def make_book(path, first, second, headers=HEADERS):
    book = openpyxl.Workbook()
    book.remove(book.active)
    for name, rows in zip(SHEETS, (first, second)):
        sheet = book.create_sheet(name)
        sheet.append(headers)
        for row in rows:
            sheet.append(row)
    book.save(path)
    book.close()


def test_overlap_and_audit(tmp_path):
    path = tmp_path / "test.xlsx"
    sale = ["001", "00123", "Bag", 2, datetime(2011, 12, 1), 10, "007", "UK"]
    refund = ["C002", *sale[1:3], -1, *sale[4:]]
    anon = ["003", *sale[1:5], 1.125, None, "UK"]
    bad = ["004", *sale[1:4], "not a date", *sale[5:]]
    free = ["005", *sale[1:5], 0, *sale[6:]]
    make_book(path, [sale, sale, refund, bad], [sale, anon, free])
    original = path.read_bytes()
    extract(path, tmp_path / "source", batch_size=2)
    assert path.read_bytes() == original
    report = audit(tmp_path)
    assert report["totals"]["n"] == 7
    assert report["totals"]["raw_amount"] == Decimal("72.25")
    assert {row["disposition"]: row["n"] for row in report["buckets"]} == {
        "refund": 1, "sale": 3, "overlap": 1, "invalid_date": 1, "invalid_price": 1
    }
    anon_group, known = report["cohorts"]
    assert anon_group["purchase_lines"] == 0 and anon_group["pence"] == 225
    assert known["purchase_lines"] == 2 and known["pence"] == 3000
    with duckdb.connect() as db:
        rows = db.read_parquet(str(tmp_path / "lines1.parquet"))
        assert rows.project("invoice,stock_code,customer_id").fetchone() == ("001", "00123", "007")
        demo = db.read_parquet(str(tmp_path / "demo_inventory.parquet"))
        assert demo.project("stock_quantity,cost_price,is_simulated").fetchone() == (
            1, Decimal("7.00"), True)
    for chart in plots(tmp_path):
        assert sum(value for _, value in chart.rows) == 3225
        assert "<svg" in chart._repr_html_()


def test_bad_headers(tmp_path):
    path = tmp_path / "bad.xlsx"
    make_book(path, [], [], HEADERS[:-1])
    with pytest.raises(ValueError, match="columns"):
        extract(path, tmp_path / "source")
