"""Authenticated, user-specific dashboard defaults and toolbar summaries."""

from contextlib import contextmanager
from datetime import date, timedelta
import json

from app.services import auth
from app.services.analytics import PERIODS
from app.services.inventory import EXPIRY_DAYS

CHARTS = ("Pie", "Bar", "Line")
DEFAULTS = dict(period="Month", chart="Pie", compare=True, low=True)


@contextmanager
def _session(engine, token, *, write=False):
    with engine.begin() as conn:
        conn.exec_driver_sql("BEGIN IMMEDIATE" if write else "BEGIN")
        actor = auth._account(conn, token)
        if not actor:
            raise PermissionError("Sign in again.")
        yield conn, actor


def _read(run, uid):
    raw = run("SELECT value FROM settings WHERE key=?", (f"toolbar:{uid}",)).scalar()
    settings = {**DEFAULTS, **json.loads(raw)} if raw else DEFAULTS.copy()
    # Older accounts may have saved a chart that has since been retired.
    if settings["chart"] not in CHARTS:
        settings["chart"] = DEFAULTS["chart"]
    return settings


def save(engine, token, *, period: str, chart: str, compare: bool, low: bool) -> None:
    """Only the signed-in account can change its own preferences."""
    with _session(engine, token, write=True) as (conn, actor):
        if (period not in PERIODS or chart not in CHARTS or
                type(compare) is not bool or type(low) is not bool):
            raise ValueError("Invalid dashboard preferences.")
        payload = json.dumps(dict(period=period, chart=chart, compare=compare, low=low))
        conn.exec_driver_sql("INSERT OR REPLACE INTO settings VALUES (?,?)",
                             (f"toolbar:{actor.id}", payload))
        auth._event(conn, "dashboard_defaults_saved", actor.id)


def summary(engine, token) -> dict:
    """Include critical stock even when the user turns off low-stock alerts."""
    with _session(engine, token) as (conn, actor):
        run = conn.exec_driver_sql
        settings = _read(run, actor.id)
        cutoff = (date.today() + timedelta(days=EXPIRY_DAYS)).isoformat()
        products = run("""
            SELECT code,name,stock,reorder_level,
                   CASE WHEN stock>0 AND expiry<=? THEN expiry END AS expiry,
                   count(*) OVER () AS total
            FROM products WHERE source='live' AND active=1
            AND (stock=0 OR (? AND stock>0 AND stock<=reorder_level) OR (stock>0 AND expiry<=?))
            ORDER BY stock=0 DESC, expiry IS NULL, expiry, stock,code LIMIT 8
        """, (cutoff, settings["low"], cutoff)).mappings().all()
        return dict(settings=settings, products=products,
                    count=products[0]["total"] if products else 0)


def recent(engine, token) -> list[dict]:
    """Never send raw audit details, account identifiers or message bodies."""
    with _session(engine, token) as (conn, actor):
        where = "" if actor.role == "Admin" else "WHERE a.user_id=?"
        args = () if actor.role == "Admin" else (actor.id,)
        rows = conn.exec_driver_sql(f"""
            SELECT a.recorded_at, a.action, u.username
            FROM audit_events a LEFT JOIN users u ON u.id=a.user_id
            {where} ORDER BY a.id DESC LIMIT 10
        """, args)
        return [dict(row) for row in rows.mappings()]
