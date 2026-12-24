"""Offline experiments on historical data. Never publish or replace model files."""

from datetime import date
import json
import sqlite3
from statistics import fmean

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.impute import SimpleImputer
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits

from app.db.database import DATABASE
from app.ml import forecasting as fc, train_churn as churn
from app.ml.features import open_history


def _compress(x: np.ndarray) -> np.ndarray:
    """Reduce the influence of extreme amounts while keeping refunds negative."""
    return np.sign(x) * np.log1p(np.abs(x))


def compare_churn(batches: list) -> list[dict]:
    """Use only development periods, reserving the original holdout."""
    results = []
    x, y = batches[0]
    previous_scores, previous_labels = [], []
    for fold, (vx, vy) in enumerate(batches[1:], 1):
        baseline = churn.fit("logistic", x, y)
        predictions = {"current": baseline.predict_proba(vx)[:, 1]}
        models = {}
        for name, weight in (("log_balanced", "balanced"), ("log_natural", None)):
            models[name] = make_pipeline(
                SimpleImputer(strategy="median", keep_empty_features=True),
                StandardScaler(),
                LogisticRegression(C=0.1, max_iter=1500, class_weight=weight,
                                   random_state=churn.SEED),
            ).fit(_compress(x), y)
            predictions[name] = models[name].predict_proba(_compress(vx))[:, 1]
        # Calibrate the natural-weight candidate using earlier out-of-fold scores only.
        logits = models["log_natural"].decision_function(_compress(vx)).reshape(-1, 1)
        predictions["rolling_calibration"] = predictions["log_natural"]
        if previous_scores:
            calibrator = LogisticRegression(random_state=churn.SEED).fit(
                np.vstack(previous_scores), np.concatenate(previous_labels))
            predictions["rolling_calibration"] = calibrator.predict_proba(logits)[:, 1]
        for name, p in predictions.items():
            scores = churn.assess(vy, p)
            results.append(dict(fold=fold, method=name, **{
                k: float(scores[k]) for k in ("pr_auc", "accuracy", "brier", "recall")
            }))
        previous_scores.append(logits)
        previous_labels.append(vy)
        x, y = np.vstack((x, vx)), np.concatenate((y, vy))
    return results


def compare_forecasts(data: tuple) -> list[dict]:
    """Compare frozen methods on six consecutive windows before the partial day."""
    start, revenue, _, _ = data
    results = []
    for i in range(6, 0, -1):
        stop = len(revenue) - 1 - i * fc.H
        if stop < 60:
            continue
        origin = str(start + (stop - 1) * fc.DAY)
        for target, _, y in fc.series(data, stop):
            method = "Prophet" if target == "Products" else "XGBoost"
            current = fc.predict(y[:stop], start, method, target != "Revenue")
            weekly = fc.predict(y[:stop], start, "Weekly naive", target != "Revenue")
            for name, values in (("current", current), ("weekly", weekly),
                                 ("blend", (current + weekly) / 2)):
                results.append(dict(target=target, origin=origin, method=name,
                                    **fc.metrics(y[stop:stop + fc.H], values)))
    return results


def _workbook() -> tuple:
    """Read recorded workbook sales without touching live transactions."""
    db = sqlite3.connect(DATABASE.as_uri() + "?mode=ro", uri=True)
    try:
        rows = [(date.fromisoformat(day), code, net, units)
                for day, code, net, units in db.execute("""
                    SELECT date(t.sold_at),p.code,sum(t.amount_pence),sum(max(t.quantity,0))
                    FROM items t JOIN products p ON p.id=t.product_id
                    WHERE t.source='retail_ii' GROUP BY 1,2 ORDER BY 1,2
                """)]
    finally:
        db.close()
    if not rows:
        raise ValueError("Import workbook sales before comparing forecasts.")
    return fc.daily(rows, rows[-1][0])


def averages(rows: list[dict], fields: tuple[str, ...]) -> dict:
    """Give each validation period equal weight, including product groups."""
    output = {}
    for method in sorted({r["method"] for r in rows}):
        groups = {}
        for row in rows:
            if row["method"] == method:
                groups.setdefault(row.get("origin", row.get("fold")), []).append(row)
        output[method] = {k: fmean(fmean(r[k] for r in group) for group in groups.values())
                          for k in fields}
    return output


def main() -> None:
    with open_history() as db, threadpool_limits(limits=2):
        _, _, _, batches = churn.development(db, churn.OUTPUT / "h90")
        scores = compare_churn(batches)
    results = {"Churn": averages(scores, ("pr_auc", "accuracy", "brier", "recall"))}
    forecasts = compare_forecasts(_workbook())
    origins = sorted({r["origin"] for r in forecasts})
    if len(origins) != 6:
        raise ValueError("Six windows require at least 241 calendar days.")
    for target in fc.TARGETS:
        subset = [r for r in forecasts if r["target"] == target]
        results[target] = averages(subset, ("MAE", "sMAPE"))
    print(json.dumps(dict(origins=origins, means=results), indent=2))


if __name__ == "__main__":
    main()
