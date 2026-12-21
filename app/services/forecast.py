"""Publish offline forecast snapshots atomically and project only permitted fields."""

from datetime import date, timedelta
import json
from math import isfinite

from app.config import ROOT
from app.services import auth, churn
from app.services.admin import _read

FOLDER = ROOT / "models" / "forecast"
SOURCES = {"retail_ii": "Workbook", "live": "Live shop"}


def _latest(source):
    if source not in SOURCES:
        raise ValueError("Unknown source.")
    return max((FOLDER / source).glob("*/report.json"), default=None)


def _current(run, source, meta):
    latest = run("SELECT max(id) FROM invoices WHERE source=?", (source,)).scalar()
    return (latest == meta["latest"] and meta["cutoff"] ==
            str(_read(run)["app_date"] if source == "retail_ii" else date.today()))


def _validate(report, source, version):
    cutoff = date.fromisoformat(report["cutoff"])
    expected = [str(cutoff + timedelta(days=i)) for i in range(1, 31)]
    outputs = report["outputs"]
    if (report["version"] != version or report["source"] != source or report["dates"] != expected
            or [r["target"] for r in outputs] != ["Revenue", "Units"] + ["Products"]*(len(outputs)-2)
            or len(outputs) > 7):
        raise ValueError("Invalid forecast period or targets.")
    for r in outputs:
        if (len(r["estimates"]) != 30 or not 1 <= len(r["history"]) <= 60
                or not all(isfinite(v) for v in r["history"] + r["estimates"])
                or (r["target"] != "Revenue" and min(r["estimates"]) < 0)
                or r["method"] != report["winners"][r["target"]]):
            raise ValueError("Invalid forecast series.")


def _publish(engine, token, source, path):
    report = json.loads(path.read_text(encoding="utf-8"))
    version = path.parent.name
    _validate(report, source, version)
    outputs = report.pop("outputs")
    revenue = outputs[0].pop("estimates")
    with engine.begin() as conn:
        run = conn.exec_driver_sql
        run("BEGIN IMMEDIATE")
        actor = auth._account(conn, token)
        if not actor or actor.role != "Admin":
            raise PermissionError("Access denied.")
        if not _current(run, source, report) or path != _latest(source):
            raise ValueError("Source has changed.")
        rows = []
        for i, series in enumerate(outputs[1:]):
            pid = None
            if i:
                pid = run("SELECT id FROM products WHERE source=? AND code=?",
                          (source, series["code"])).scalar_one()
            for j, units in enumerate(series.pop("estimates")):
                rows.append((pid, report["cutoff"], report["dates"][j], units,
                             None if i else round(revenue[j]*100)))
        metadata = dict(source=source, cutoff=report["cutoff"], latest=report["latest"],
                        series=outputs, validated=bool(report["folds"]))
        run("""INSERT OR IGNORE INTO model_versions(task,version,metadata_json)
               VALUES ('forecast',?,?)""", (version, json.dumps(metadata)))
        mid = run("SELECT id FROM model_versions WHERE task='forecast' AND version=?",
                  (version,)).scalar_one()
        if not run("SELECT 1 FROM forecasts WHERE model_id=? LIMIT 1", (mid,)).first():
            run("""INSERT INTO forecasts(product_id,cutoff,target_date,units,revenue_pence,model_id)
                   VALUES (?,?,?,?,?,?)""", [(*row, mid) for row in rows])
        run("INSERT OR REPLACE INTO settings(key,value) VALUES (?,?)",
            ("forecast:"+source, str(mid)))
        run("DELETE FROM settings WHERE key=?", ("forecast_failed:"+source,))
        auth._event(conn, "forecast_refresh", actor.id, f"{source} {version}")
    return version


def refresh(engine, token, source):
    actor = auth.require(engine, token, "Forecast")
    if actor.role != "Admin":
        raise PermissionError("Access denied.")
    path = _latest(source)
    try:
        if path is None:
            raise FileNotFoundError
        return _publish(engine, token, source, path)
    except PermissionError:
        raise
    except Exception as exc:
        with engine.begin() as conn:
            conn.exec_driver_sql("INSERT OR REPLACE INTO settings(key,value) VALUES (?,?)",
                                 ("forecast_failed:"+source, "1"))
            auth._event(conn, "forecast_failed", actor.id, type(exc).__name__)
        raise ValueError("Forecast unavailable or outdated. Run the offline forecast command.") from exc


def refresh_predictions(engine, token, source):
    """Independent transactions keep the last successful snapshot for each task."""
    auth.require(engine, token, "Churn risk")
    _latest(source)
    messages = []
    for name, operation in (("Forecast", refresh), ("Churn", churn.refresh)):
        try:
            operation(engine, token, source)
            messages.append((True, name + " refreshed."))
        except ValueError as exc:
            messages.append((False, f"{name} · {exc}"))
    return messages


def snapshot(engine, token, source):
    admin = auth.require(engine, token, "Forecast").role == "Admin"
    path = _latest(source)
    with engine.connect() as conn:
        run = conn.exec_driver_sql
        projection = "m.metadata_json" if admin else "json_remove(m.metadata_json,'$.series[0]')"
        model = run(f"""SELECT m.id,m.version,{projection} AS metadata_json FROM model_versions m
                       JOIN settings s ON m.id=cast(s.value AS INTEGER)
                       WHERE s.key=? AND m.task='forecast'""", ("forecast:"+source,)).first()
        if not model:
            return dict(admin=admin, series=[])
        meta = json.loads(model.metadata_json)
        if meta["source"] != source:
            raise ValueError("Mismatched source.")
        failed = run("SELECT 1 FROM settings WHERE key=?", ("forecast_failed:"+source,)).first()
        stale = bool(failed or not path or path.parent.name != model.version
                     or not _current(run, source, meta))
        columns = "f.units,f.revenue_pence" if admin else "f.units"
        results = run(f"""SELECT p.code,p.name,f.target_date,{columns} FROM forecasts f
                          LEFT JOIN products p ON p.id=f.product_id
                          WHERE f.model_id=? ORDER BY f.target_date""", (model.id,))
        values, names, dates, sales = {}, {}, [], []
        for row in results:
            values.setdefault(row.code, []).append(row.units)
            names[row.code] = row.name
            if row.code is None:
                dates.append(row.target_date)
                if admin:
                    sales.append(row.revenue_pence / 100)
        series = meta["series"]
        for item in series:
            if not admin:
                item.pop("method", None)
            if item["target"] == "Revenue":
                item["estimates"] = sales
            else:
                item["estimates"] = values[item["code"]]
            if item["target"] == "Products":
                item["name"] = names[item["code"]] or item["code"]
                item["change"] = sum(item["estimates"]) - sum(item["history"][-30:])
        return dict(admin=admin, version=model.version if admin else None, stale=stale, dates=dates,
                    cutoff=meta["cutoff"], validated=meta["validated"], series=series)
