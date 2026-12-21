"""Build development cohorts only. Final evaluation belongs to the training step."""

import argparse
from datetime import date, timedelta
import json
from pathlib import Path
from time import perf_counter

import pyarrow.compute as pc
import pyarrow.parquet as pq

from app.config import ROOT
from app.ml.features import FEATURES, check_horizon, gap_summary, labelled, open_history

OUTPUT = ROOT / "data" / "processed" / "churn"
DAY = timedelta(days=1)


def schedule(first: date, observed_until: date, horizon: int):
    """Reserve the latest eligible date and allow at least 180 days of initial history."""
    check_horizon(horizon)
    holdout = observed_until - horizon * DAY
    stride = max(30, horizon + 1) * DAY
    cutoff = holdout - stride
    development = []
    while cutoff >= first + 179 * DAY:
        development.append(cutoff)
        cutoff -= stride
    if len(development) < 2:
        raise ValueError("Insufficient history for training, validation and a separate test.")
    return list(reversed(development)), holdout


def counts(table):
    positive = pc.sum(table["churn"]).as_py() or 0
    return dict(rows=table.num_rows, retained=table.num_rows-positive, churn=positive)


def build(db, folder: Path, horizon: int = 90):
    first, last = db.execute("""
        SELECT min(cast(invoice_date AS DATE)), max(cast(invoice_date AS DATE)) FROM history
    """).fetchone()
    if not first or not last:
        raise ValueError("Missing transaction dates.")
    # Last workbook day ends at 12:50. Do not assume observation to midnight.
    observed_until = last - DAY
    cutoffs, holdout = schedule(first, observed_until, horizon)
    folder.mkdir(parents=True, exist_ok=True)
    summary = dict(horizon_days=horizon, observed_until=observed_until,
                   test_cutoff=holdout, features=FEATURES,
                   training_gaps=gap_summary(db, cutoffs[0], horizon), snapshots=[], folds=[])
    for cutoff in cutoffs:
        table = labelled(db, cutoff, observed_until, horizon)
        filename = f"{cutoff}.parquet"
        info = dict(cutoff=cutoff, label_end=cutoff+horizon*DAY, file=filename, **counts(table))
        if not info["rows"]:
            raise ValueError(f"No eligible customers at {cutoff}")
        pq.write_table(table, folder / filename)
        earlier = summary["snapshots"]
        if earlier:
            train = {k: sum(s[k] for s in earlier) for k in ("rows", "retained", "churn")}
            summary["folds"].append(dict(train_files=[s["file"] for s in earlier],
                                         train_counts=train, validation=filename))
            print("Train", train, "validation", cutoff, counts(table), flush=True)
        earlier.append(info)
    (folder / "manifest.json").write_text(json.dumps(summary, default=str, indent=2),
                                           encoding="utf-8")
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--horizon", type=int, default=90)
    args = parser.parse_args()
    start = perf_counter()
    with open_history() as db:
        result = build(db, OUTPUT / f"h{args.horizon}", args.horizon)
    print("Training gaps", result["training_gaps"])
    print("Reserved test cutoff", result["test_cutoff"])
    print("Elapsed seconds", round(perf_counter()-start, 2))
