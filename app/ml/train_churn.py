"""Train offline. Run with python -m app.ml.train_churn after build_features."""

import argparse
from datetime import datetime, timezone
from importlib.metadata import version
import json
from pathlib import Path
import platform

import joblib
import numpy as np
import pyarrow.parquet as pq
from sklearn import metrics
from sklearn.calibration import calibration_curve
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.utils.class_weight import compute_sample_weight
from threadpoolctl import threadpool_limits
from xgboost import XGBClassifier

from app.config import ROOT
from app.ml.build_features import DAY, OUTPUT, counts, schedule
from app.ml.features import FEATURES, labelled, open_history

SEED = 42
MODELS = ("logistic", "forest", "xgboost")
RULE = "Highest mean validation average precision, ties favor logistic then forest."
DEST = ROOT / "models" / "churn"


def matrix(table):
    missing = set(FEATURES).difference(table.column_names)
    if missing:
        raise ValueError(f"Missing predictors {sorted(missing)}")
    return np.column_stack([table[name].to_numpy() for name in FEATURES]).astype(float)


def fit(name, x, y):
    if set(np.unique(y)) != {0, 1}:
        raise ValueError("Training requires both classes.")
    estimator = {
        "logistic": LogisticRegression(max_iter=1500, random_state=SEED),
        "forest": RandomForestClassifier(n_estimators=120, min_samples_leaf=5,
                                         random_state=SEED, n_jobs=2),
        "xgboost": XGBClassifier(n_estimators=120, max_depth=4, learning_rate=0.06,
                                 tree_method="hist", random_state=SEED, n_jobs=2),
    }[name]
    model = Pipeline([
        ("median", SimpleImputer(strategy="median", keep_empty_features=True)),
        ("scale", StandardScaler() if name == "logistic" else "passthrough"),
        ("classifier", estimator),
    ])
    return model.fit(x, y, classifier__sample_weight=compute_sample_weight("balanced", y))


def assess(y, probability):
    pred = probability >= 0.5
    both = len(np.unique(y)) == 2
    observed, predicted = calibration_curve(y, probability, n_bins=10)
    return dict(
        rows=len(y), prevalence=float(np.mean(y)),
        precision=metrics.precision_score(y, pred, zero_division=0),
        recall=metrics.recall_score(y, pred, zero_division=0),
        f1=metrics.f1_score(y, pred, zero_division=0),
        accuracy=metrics.accuracy_score(y, pred),
        roc_auc=metrics.roc_auc_score(y, probability) if both else None,
        pr_auc=metrics.average_precision_score(y, probability) if both else None,
        confusion=metrics.confusion_matrix(y, pred, labels=[0, 1]).tolist(),
        brier=metrics.brier_score_loss(y, probability, pos_label=1),
        calibration=dict(predicted=predicted.tolist(), observed=observed.tolist()),
    )


def development(db, folder: Path):
    meta = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    first, last = db.execute(
        "SELECT min(invoice_date)::DATE, max(invoice_date)::DATE FROM history"
    ).fetchone()
    horizon = meta["horizon_days"]
    dates, test = schedule(first, last - DAY, horizon)
    if (meta["features"] != list(FEATURES) or meta["test_cutoff"] != str(test)
            or meta["observed_until"] != str(last - DAY)
            or len(meta["snapshots"]) != len(dates) or len(meta["folds"]) != len(dates)-1):
        raise ValueError("Invalid schedule or feature schema.")
    batches, files = [], []
    for i, (cutoff, info) in enumerate(zip(dates, meta["snapshots"])):
        filename = f"{cutoff}.parquet"
        end = cutoff + horizon * DAY
        if (info["file"] != filename or info["cutoff"] != str(cutoff)
                or info["label_end"] != str(end) or end >= (dates + [test])[i+1]):
            raise ValueError("Invalid label window.")
        if i:
            fold = meta["folds"][i-1]
            if fold["train_files"] != files or fold["validation"] != filename:
                raise ValueError("Invalid chronological fold.")
        table = pq.read_table(folder / filename)
        if (set(table["cutoff"].to_pylist()) != {cutoff}
                or len(table["customer_id"].unique()) != len(table)
                or any(info[k] != v for k, v in counts(table).items())
                or set(table["churn"].unique().to_pylist()) != {0, 1}):
            raise ValueError("Check cohort dates, counts and presence of both classes.")
        files.append(filename)
        batches.append((matrix(table), table["churn"].to_numpy()))
    return first, test, meta, batches


def train(db, folder: Path, destination: Path):
    first, test, meta, batches = development(db, folder)
    scores = {name: [] for name in MODELS}
    print(RULE, flush=True)
    with threadpool_limits(limits=2):
        x, y = batches[0]
        for valid_x, valid_y in batches[1:]:
            for name in MODELS:
                fitted = fit(name, x, y)
                scores[name].append(assess(valid_y, fitted.predict_proba(valid_x)[:, 1]))
            x, y = np.vstack((x, valid_x)), np.concatenate((y, valid_y))
        means = {k: {m: float(np.mean([row[m] for row in rows]))
                     for m in ("pr_auc", "roc_auc", "precision", "recall", "f1",
                               "accuracy", "brier")} for k, rows in scores.items()}
        selected = max(MODELS, key=lambda k: means[k]["pr_auc"])
        final = fit(selected, x, y)
        print("Validation", means, "Selected", selected, flush=True)
        horizon = meta["horizon_days"]
        holdout = labelled(db, test, test + horizon * DAY, horizon)
        test_x = matrix(holdout)
        probabilities = final.predict_proba(test_x)[:, 1]
        result = assess(holdout["churn"].to_numpy(), probabilities)
        run = destination / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        run.mkdir(parents=True, exist_ok=False)
        path = run / "pipeline.joblib"
        joblib.dump(final, path, compress=3)
        # Only deserialize the file just written by this process.
        restored = joblib.load(path)
        np.testing.assert_allclose(restored.predict_proba(test_x)[:, 1], probabilities,
                                   atol=1e-12, rtol=0)
    report = dict(rule=RULE, seed=SEED, threshold=0.5, selected=selected,
                  validation=scores, means=means, test=result, metadata=meta,
                  first_date=str(first), training_rows=len(y), dtype="float64",
                  python=platform.python_version(), run_id=run.name,
                  versions={p: version(p) for p in ("scikit-learn", "numpy", "scipy",
                                                    "joblib", "xgboost", "pyarrow", "duckdb")})
    (run / "report.json").write_text(json.dumps(report, indent=2, allow_nan=False),
                                     encoding="utf-8")
    print("Test", result, "Saved", run, flush=True)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--horizon", type=int, default=90)
    args = parser.parse_args()
    with open_history() as db:
        train(db, OUTPUT / f"h{args.horizon}", DEST / f"h{args.horizon}")
