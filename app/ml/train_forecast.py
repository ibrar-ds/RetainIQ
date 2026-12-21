"""Run offline with python -m app.ml.train_forecast --source retail_ii."""

import argparse
from datetime import date, datetime, timezone
from importlib.metadata import version
import json

from app.config import ROOT
from app.db.database import DATABASE, engine_for
from app.ml.forecasting import build
from app.services.admin import _read


def train(engine, source, destination):
    with engine.connect() as conn:
        run = conn.exec_driver_sql
        run("BEGIN")
        cutoff = _read(run)["app_date"] if source == "retail_ii" else date.today()
        latest = run("SELECT max(id) FROM invoices WHERE source=?", (source,)).scalar()
        result = run("""
            SELECT date(t.sold_at),p.code,sum(t.amount_pence),
                   sum(CASE WHEN t.quantity>0 THEN t.quantity ELSE 0 END)
            FROM items t JOIN products p ON t.product_id=p.id
            WHERE t.source=? AND date(t.sold_at)<=?
            GROUP BY date(t.sold_at),p.code ORDER BY 1,2
        """, (source, str(cutoff)))
        rows = [(date.fromisoformat(d), code, net, units) for d, code, net, units in result]
    report = build(rows, cutoff)
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    report.update(source=source, latest=latest, version=run_id, seed=42,
                  packages={k: version(k) for k in ("prophet", "cmdstanpy", "xgboost",
                                                   "pandas", "numpy")})
    folder = destination / source / run_id
    folder.mkdir(parents=True, exist_ok=False)
    temp = folder / "report.tmp"
    temp.write_text(json.dumps(report, allow_nan=False, indent=2), encoding="utf-8")
    temp.rename(folder / "report.json")
    print(report["means"], report["winners"], folder, flush=True)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", choices=("live", "retail_ii"), default="retail_ii")
    args = parser.parse_args()
    if not DATABASE.is_file():
        raise SystemExit("Set up the shop database first.")
    db = engine_for()
    try:
        train(db, args.source, ROOT / "models" / "forecast")
    finally:
        db.dispose()
