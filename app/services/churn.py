"""Admin-only snapshots. Browsing never imports a training pipeline."""

from datetime import date, datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
import json
from statistics import fmean

from app.config import ROOT
from app.services import auth
from app.services.admin import _read, preferences

MODELS = ROOT / "models" / "churn" / "h90"
SOURCES = {"retail_ii": "Workbook", "live": "Live shop"}
ADVICE = {
    "Low": "Maintain normal service and monitor the next purchase.",
    "Medium": "Check recent purchase gaps and consider a reminder with consent.",
    "High": "Review service issues and returns before considering a personal follow-up.",
}


def band(probability: float) -> str:
    return "Low" if probability < 0.4 else "High" if probability > 0.7 else "Medium"


def exposure(probability: float, pence: int) -> int:
    return int((Decimal(str(probability)) * pence).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def _day(source: str, config) -> date:
    if source not in SOURCES:
        raise ValueError("Unknown source.")
    return config["app_date"] if source == "retail_ii" else date.today()


def _model(horizon):
    root = MODELS if horizon == 90 else MODELS.parent / f"h{horizon}"
    runs = [p.parent for p in root.glob("*/report.json") if p.parent.name.endswith("Z")]
    return max(runs, default=None)


def _stamp(conn, source, folder):
    def modified(path):
        return path.stat().st_mtime_ns if path and path.is_file() else None

    files = [modified(folder / name) if folder else None
             for name in ("pipeline.joblib", "report.json")]
    if source == "retail_ii":
        files.extend(modified(ROOT / "data" / "processed" / "retail" / f"lines{i}.parquet")
                     for i in (1, 2))
    latest = conn.exec_driver_sql("SELECT max(id) FROM invoices WHERE source=?", (source,)).scalar()
    changed = conn.exec_driver_sql("""
        SELECT max(id) FROM audit_events
        WHERE action IN ('customer_blocked','customer_unblocked')
    """).scalar()
    return [latest, changed, *files]


def _state(conn, source):
    raw = conn.exec_driver_sql("SELECT value FROM settings WHERE key=?",
                               ("churn:" + source,)).scalar()
    return json.loads(raw) if raw else {}


def _save(conn, source, state):
    conn.exec_driver_sql("INSERT OR REPLACE INTO settings(key,value) VALUES (?,?)",
                         ("churn:" + source, json.dumps(state)))


def _store(engine, token, source, day, folder, stamp, scores, horizon):
    with engine.begin() as conn:
        run = conn.exec_driver_sql
        run("BEGIN IMMEDIATE")
        actor = auth._account(conn, token)
        if not actor or actor.role != "Admin":
            raise PermissionError("Access denied.")
        config = _read(run)
        if (stamp != _stamp(conn, source, folder) or horizon != config["horizon"]
                or folder != _model(horizon) or day != _day(source, config)):
            raise ValueError("Data changed during refresh.")
        run("""INSERT OR IGNORE INTO model_versions(task,version,metadata_json)
               VALUES ('churn',?,?)""", (folder.name, json.dumps(
                   dict(horizon=horizon, model="logistic", units="log odds", baseline="training mean"))))
        model_id = run("SELECT id FROM model_versions WHERE task='churn' AND version=?",
                       (folder.name,)).scalar_one()
        rows = []
        for cid, code in run("SELECT id,code FROM customers WHERE source=? AND blocked=0", (source,)):
            if code in scores:
                prob, info = scores[code]
                rows.append((cid, model_id, day.isoformat(), prob, json.dumps(info, allow_nan=False),
                             exposure(prob, info["spend"])))
        run("""DELETE FROM predictions WHERE model_id=? AND cutoff=? AND customer_id IN
               (SELECT id FROM customers WHERE source=?)""", (model_id, day.isoformat(), source))
        if rows:
            run("""INSERT INTO predictions(customer_id,model_id,cutoff,probability,explanation,
                   exposure_pence) VALUES (?,?,?,?,?,?)""", rows)
        state = dict(horizon=horizon, version=folder.name, cutoff=day.isoformat(), stamp=stamp,
                     refreshed=datetime.now(timezone.utc).isoformat(timespec="seconds"))
        _save(conn, source, state)
        auth._event(conn, "churn_refresh", actor.id, f"{source} {folder.name} rows={len(rows)}")
        return len(rows)


def refresh(engine, token, source: str) -> int:
    actor = auth.require(engine, token, "Churn risk")
    config = preferences(engine, token)
    day, horizon = _day(source, config), config["horizon"]
    try:
        folder = _model(horizon)
        if not folder or not (folder / "pipeline.joblib").is_file():
            raise FileNotFoundError
        with engine.connect() as conn:
            stamp = _stamp(conn, source, folder)
        from app.ml.churn_score import score
        scores = score(engine, source, day, folder, horizon)
        return _store(engine, token, source, day, folder, stamp, scores, horizon)
    except PermissionError:
        raise
    except Exception as exc:
        # A failed refresh must never replace the last successful snapshot.
        with engine.begin() as conn:
            conn.exec_driver_sql("BEGIN IMMEDIATE")
            _save(conn, source, dict(_state(conn, source), failed=True))
            auth._event(conn, "churn_failed", actor.id, type(exc).__name__)
        raise ValueError("Refresh failed. Check the local Step 12 model, ML packages and source data.") from exc


def snapshot(engine, token, source: str):
    auth.require(engine, token, "Churn risk")
    config = preferences(engine, token)
    day, folder = _day(source, config), _model(config["horizon"])
    ready = bool(folder and (folder / "pipeline.joblib").is_file())
    with engine.connect() as conn:
        state = _state(conn, source)
        stale = bool(state.get("version") and (
            state.get("failed") or state.get("horizon", 90) != config["horizon"]
            or not ready or state["version"] != folder.name
            or state["cutoff"] != day.isoformat() or state["stamp"] != _stamp(conn, source, folder)))
        records = conn.exec_driver_sql("""
            SELECT c.code,c.name,c.phone,p.probability,p.exposure_pence,p.explanation
            FROM predictions p JOIN customers c ON c.id=p.customer_id
            JOIN model_versions m ON m.id=p.model_id
            WHERE c.source=? AND c.blocked=0 AND m.task='churn' AND m.version=? AND p.cutoff=?
            ORDER BY p.probability DESC,c.code
        """, (source, state.get("version"), state.get("cutoff")))
        rows = [dict(code=r.code, name=r.name or f"Customer-{r.code}", phone=r.phone or "",
                     probability=r.probability, band=band(r.probability), exposure=r.exposure_pence,
                     **json.loads(r.explanation)) for r in records]
    importance = {key: fmean(abs(r["shap"][key]) for r in rows)
                  for key in rows[0]["shap"]} if rows else {}
    return dict(state=state, horizon=config["horizon"], day=day, ready=ready, stale=stale, rows=rows, importance=importance)


def matches(rows, query: str, level: str):
    term = query.strip().casefold()
    return [r for r in rows if (level == "All" or r["band"] == level)
            and any(term in r[field].casefold() for field in ("code", "name", "phone"))]
