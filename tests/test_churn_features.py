"""Synthetic boundary tests independent of the private workbook."""

from datetime import date, datetime, time, timedelta

import duckdb
import pyarrow as pa
import pytest

from app.ml.build_features import build, schedule
from app.ml.features import FEATURES, inference, labelled

T = date(2024, 2, 29)
DAY = timedelta(days=1)


def event(buyer, offset, number, amount=100, product="P", description="BAG"):
    return dict(customer_id=buyer, invoice=number, stock_code=product, description=description,
                invoice_date=datetime.combine(T+offset*DAY, time(23, 59, 59)),
                quantity=1 if amount > 0 else -1, amount_pence=amount, included=True,
                churn_purchase=amount > 0 and buyer is not None, cancellation=amount < 0)


@pytest.fixture
def db():
    with duckdb.connect(config={"threads": 2}) as conn:
        yield conn


def test_boundaries_and_censoring(db):
    history = [event("A", 0, "01"), event("B", 0, "02"), event("C", 0, "03"),
               event(None, 0, "04"), event("D", 0, "C05", -100),
               event("A", 90, "06"), event("B", 91, "07"), event("C", 1, "C08", -100),
               event("E", 1, "09"), dict(event("C", 2, "10"), included=False)]
    db.register("history", pa.Table.from_pylist(history))
    result = labelled(db, T, T+91*DAY)
    assert dict(zip(result["customer_id"].to_pylist(), result["churn"].to_pylist())) == {
        "A": 0, "B": 1, "C": 1}
    assert result["recency_days"].to_pylist() == [0, 0, 0]
    assert labelled(db, T, T+91*DAY, 91)["churn"].to_pylist() == [0, 0, 1]
    with pytest.raises(ValueError, match="Incomplete"):
        labelled(db, T, T+89*DAY)
    with pytest.raises(ValueError):
        labelled(db, T, T+90*DAY, 0)
    assert "churn" not in inference(db, T+91*DAY).column_names


def test_future_invariance_and_features(db):
    history = [event("001", -100, "a"), event("001", -90, "b"),
               event("001", -70, "c", 200, "K", "CUP"), event("001", -70, "c"),
               event("001", -1, "C1", -50), event("002", 0, "d")]
    db.register("history", pa.Table.from_pylist(history))
    before = inference(db, T)
    assert before.column_names == ["customer_id", "cutoff", *FEATURES]
    row, other = before.to_pylist()
    assert row["customer_id"] == "001"
    assert (row["recency_days"], row["frequency"], row["tenure_days"]) == (70, 3, 100)
    assert row["monetary_pence"] == row["trailing_year_pence"] == 450
    assert row["avg_order_pence"] == pytest.approx(500 / 3)
    assert row["avg_basket_units"] == pytest.approx(4 / 3)
    assert (row["mean_gap_days"], row["last_gap_days"], row["gap_change_days"]) == (15, 20, 10)
    assert (row["recent_pence"], row["prior_pence"], row["spend_change_pence"]) == (250, 200, 50)
    assert row["category_count"] == row["distinct_products"] == 2
    assert row["return_rate"] == pytest.approx(0.2)
    assert row["refund_pence"] == 50 and row["cancellation_lines"] == 1
    assert other["mean_gap_days"] is None and other["gap_change_days"] is None
    future = [event("001", 1, "z", 99999, description="PEN"),
              event("002", 2, "C2", -999), event("003", 500, "x")]
    db.register("history", pa.Table.from_pylist(future + history))
    assert inference(db, T).equals(before)
    assert labelled(db, T, T+90*DAY).select(before.column_names).equals(before)


def test_folds_and_reserved_period(db, tmp_path):
    db.register("history", pa.Table.from_pylist([event("001", offset, str(offset))
                                                 for offset in range(-720, 1, 30)]))
    result = build(db, tmp_path)
    assert result["test_cutoff"] == T - 91*DAY
    assert not (tmp_path / f"{result['test_cutoff']}.parquet").exists()
    files = {s["file"]: s for s in result["snapshots"]}
    assert len(result["folds"]) >= 2
    for fold in result["folds"]:
        train = [files[f] for f in fold["train_files"]]
        valid = files[fold["validation"]]
        assert max(s["label_end"] for s in train) < valid["cutoff"]
        assert valid["label_end"] < result["test_cutoff"]
        assert fold["train_counts"]["rows"] == sum(s["rows"] for s in train)
    with pytest.raises(ValueError, match="Insufficient"):
        schedule(T, T+90*DAY, 90)
