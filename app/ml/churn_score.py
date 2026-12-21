"""Offline-compatible inference for the selected Step 12 logistic pipeline."""

import json
from datetime import date
from importlib.metadata import version
from pathlib import Path

import duckdb
import joblib
import numpy as np
import pyarrow as pa
from scipy.special import expit
from sklearn.linear_model import LogisticRegression

from app.ml.features import FEATURES, inference, open_history
from app.ml.train_churn import matrix


def explain(model, table):
    """Exact interventional linear SHAP relative to mean training log odds."""
    classifier = model.named_steps["classifier"]
    if not isinstance(classifier, LogisticRegression) or list(classifier.classes_) != [0, 1]:
        raise ValueError("Expected a binary logistic model.")
    x = matrix(table)
    # StandardScaler centers the imputed training distribution at zero.
    z = model[:-1].transform(x)
    base = float(classifier.intercept_[0])
    values = z * classifier.coef_[0]
    logits = base + values.sum(axis=1)
    probabilities = model.predict_proba(x)[:, 1]
    if (not np.isfinite(values).all() or not np.isfinite(probabilities).all()
            or not np.allclose(logits, model.decision_function(x), rtol=0, atol=1e-8)
            or not np.allclose(expit(logits), probabilities, rtol=0, atol=1e-10)):
        raise ValueError("Explanation does not match the model.")
    return base, values, probabilities


def _live(engine, day: date):
    with engine.connect() as conn:
        rows = conn.exec_driver_sql("""
            SELECT c.code AS customer_id, i.number AS invoice, t.sold_at AS invoice_date,
                   p.code AS stock_code, t.description, t.quantity, t.amount_pence,
                   1 AS included, 1 AS churn_purchase, 0 AS cancellation
            FROM items t JOIN invoices i ON i.id=t.invoice_id
            JOIN products p ON t.product_id=p.id JOIN customers c ON c.id=i.customer_id
            WHERE t.source='live' AND c.blocked=0 AND date(t.sold_at)<=?
        """, (day.isoformat(),))
        history = [dict(r) for r in rows.mappings()]
    if not history:
        return None
    with duckdb.connect(config={"threads": 2}) as db:
        db.register("history", pa.Table.from_pylist(history))
        return inference(db, day)


def _has_import(engine):
    with engine.connect() as conn:
        return conn.exec_driver_sql(
            "SELECT 1 FROM customers WHERE source='retail_ii' LIMIT 1"
        ).first() is not None


def score(engine, source: str, day: date, folder: Path, horizon: int = 90):
    report = json.loads((folder / "report.json").read_text(encoding="utf-8"))
    if (report["run_id"] != folder.name or report["selected"] != "logistic"
            or report["metadata"]["features"] != list(FEATURES)
            or report["metadata"]["horizon_days"] != horizon
            or any(s["label_end"] >= str(day) for s in report["metadata"].get("snapshots", []))
            or report["versions"]["scikit-learn"] != version("scikit-learn")):
        raise ValueError("Incompatible churn model.")
    # Only the server's trusted, local training directory is used.
    model = joblib.load(folder / "pipeline.joblib")
    if source == "live":
        table = _live(engine, day)
    else:
        with open_history() as db:
            table = inference(db, day)
        if table is not None:
            with engine.connect() as conn:
                codes = set(conn.exec_driver_sql(
                    "SELECT code FROM customers WHERE source='retail_ii' AND blocked=0"
                ).scalars())
            if not codes and not _has_import(engine):
                raise ValueError("Import the workbook into SQLite first.")
            table = table.filter(pa.array([code in codes for code in table["customer_id"].to_pylist()],
                                          type=pa.bool_()))
    if table is None or not len(table):
        return {}
    base, values, probabilities = explain(model, table)
    return {
        code: (float(prob), dict(base=base, shap=dict(zip(FEATURES, vector.tolist())),
                                 spend=spend))
        for code, prob, vector, spend in zip(table["customer_id"].to_pylist(), probabilities,
                                            values, table["trailing_year_pence"].to_pylist())
    }
