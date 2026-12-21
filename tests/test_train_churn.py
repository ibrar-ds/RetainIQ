"""Exercise the complete training path using synthetic buyers only."""

from datetime import date, timedelta
import json

import duckdb
import numpy as np
import pyarrow as pa
import pytest

from app.ml.build_features import build
from app.ml.train_churn import MODELS, assess, development, fit, matrix, train


def test_invalid_inputs():
    with pytest.raises(ValueError, match="Missing predictors"):
        matrix(pa.table({"customer_id": ["001"]}))
    with pytest.raises(ValueError, match="both classes"):
        fit("logistic", np.ones((2, 1)), np.zeros(2))
    report = assess(np.zeros(2, dtype=int), np.array([0.1, 0.7]))
    assert report["pr_auc"] is report["roc_auc"] is None
    assert report["confusion"] == [[1, 1], [0, 0]]


def test_training_smoke(tmp_path):
    rows = [
        dict(customer_id=str(buyer), invoice=f"{buyer}-{day}", stock_code="A",
             description="BAG", invoice_date=date(2020, 1, 1)+timedelta(days=day),
             quantity=1, amount_pence=100+buyer, included=True,
             churn_purchase=True, cancellation=False)
        for buyer in range(12) for day in range(0, 511, 30)
        if buyer % 2 or day == 0
    ]
    with duckdb.connect() as db:
        db.register("history", pa.Table.from_pylist(rows))
        build(db, tmp_path)
        report = train(db, tmp_path, tmp_path / "models")
        run = tmp_path / "models" / report["run_id"]
        assert (run / "pipeline.joblib").is_file()
        assert json.loads((run / "report.json").read_text()) == report
        assert set(report["means"]) == set(MODELS)
        assert report["test"]["rows"] == 12
        assert report["means"][report["selected"]]["pr_auc"] == max(
            row["pr_auc"] for row in report["means"].values())
        manifest = tmp_path / "manifest.json"
        meta = json.loads(manifest.read_text())
        meta["folds"][0]["train_files"].append(meta["folds"][0]["validation"])
        manifest.write_text(json.dumps(meta))
        with pytest.raises(ValueError, match="chronological"):
            development(db, tmp_path)
        meta["snapshots"][0]["label_end"] = meta["test_cutoff"]
        manifest.write_text(json.dumps(meta))
        with pytest.raises(ValueError, match="label window"):
            development(db, tmp_path)
