"""Local preferences, account administration, contact inbox and consistent backups."""

from contextlib import contextmanager
from datetime import date
import json
from pathlib import Path
import re
import sqlite3
from tempfile import TemporaryDirectory

from app.services import auth, contact_mail
from app.services.analytics import DEMO_DATE

PAGE = "Users and settings"
FIRST = date(2009, 12, 1)
DEFAULTS = dict(horizon=90, low_stock=0, lead_days=0, app_date=DEMO_DATE)
LIMITS = {"horizon": (1, 365), "low_stock": (0, 1_000_000_000), "lead_days": (0, 3650)}


def _read(run):
    raw = run("SELECT value FROM settings WHERE key='preferences'").scalar()
    if not raw:
        return DEFAULTS.copy()
    values = json.loads(raw)
    values["app_date"] = date.fromisoformat(values["app_date"])
    return values


def preferences(engine, token):
    """Both roles use these non-sensitive defaults on shared pages."""
    auth.require(engine, token, "Dashboard")
    with engine.connect() as conn:
        return _read(conn.exec_driver_sql)


@contextmanager
def _access(engine, token, write=False, contact=False):
    with engine.begin() as conn:
        conn.exec_driver_sql("BEGIN IMMEDIATE" if write else "BEGIN")
        actor = auth._account(conn, token)
        if not actor or (not contact and actor.role != "Admin"):
            raise PermissionError("Access denied.")
        yield conn, actor


def save(engine, token, *, horizon, low_stock, lead_days, app_date):
    with _access(engine, token, True) as (conn, actor):
        values = dict(horizon=horizon, low_stock=low_stock, lead_days=lead_days)
        for key, (lo, hi) in LIMITS.items():
            if type(values[key]) is not int or not lo <= values[key] <= hi:
                raise ValueError(f"Enter a whole number from {lo} to {hi} for {key}.")
        if type(app_date) is not date or not FIRST <= app_date <= DEMO_DATE:
            raise ValueError("Select a date within the workbook period.")
        values["app_date"] = app_date.isoformat()
        payload = json.dumps(values)
        conn.exec_driver_sql("INSERT OR REPLACE INTO settings VALUES ('preferences',?)", (payload,))
        auth._event(conn, "preferences_saved", actor.id, payload)


def overview(engine, token, offset=0):
    with _access(engine, token) as (conn, actor):
        if type(offset) is not int or offset < 0:
            raise ValueError("Invalid page.")
        run = conn.exec_driver_sql
        users = run("SELECT id,username,role,active FROM users ORDER BY username").mappings()
        events = run("""
            SELECT a.recorded_at AS UTC,u.username AS Actor,a.action AS Action,a.details AS Details
            FROM audit_events a LEFT JOIN users u ON u.id=a.user_id
            ORDER BY a.id DESC LIMIT 50 OFFSET ?
        """, (offset,)).mappings()
        inbox = run("""SELECT m.created_at AS UTC,u.username AS Sender,m.email AS Email,
                       m.subject AS Subject,m.body AS Message FROM contact_messages m
                       JOIN users u ON u.id=m.user_id ORDER BY m.id DESC LIMIT 50""").mappings()
        return dict(actor=actor.id, users=list(map(dict, users)), settings=_read(run),
                    events=list(map(dict, events)), messages=list(map(dict, inbox)))


def update_user(engine, token, user_id, role, active, password=""):
    with _access(engine, token, True) as (conn, actor):
        if role not in ("Admin", "Staff") or type(active) is not bool or type(user_id) is not int:
            raise ValueError("Invalid account options.")
        run = conn.exec_driver_sql
        row = run("SELECT username,role,active FROM users WHERE id=?", (user_id,)).first()
        if not row:
            raise ValueError("Account no longer exists.")
        if row.role == "Admin" and row.active and (not active or role != "Admin"):
            if not run("SELECT 1 FROM users WHERE active=1 AND role='Admin' AND id<>?",
                       (user_id,)).first():
                raise ValueError("Keep at least one active Admin.")
        if role == row.role and active == bool(row.active) and not password:
            raise ValueError("No changes selected.")
        hashed = auth._new_credentials(row.username, password)[1] if password else None
        run("""UPDATE users SET role=?,active=?,password_hash=coalesce(?,password_hash)
               WHERE id=?""", (role, int(active), hashed, user_id))
        auth._event(conn, "user_updated", actor.id,
                    f"account={user_id} role={role} active={active} password_changed={bool(hashed)}")
        return actor.id == user_id


def contact(engine, token, email, subject, body):
    with _access(engine, token, True, contact=True) as (conn, actor):
        email, subject, body = email.strip(), subject.strip(), body.strip()
        if (len(email) > 254 or not re.fullmatch(
                r"[A-Za-z0-9_+%-]+(?:\.[A-Za-z0-9_+%-]+)*@(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}"
                r"[A-Za-z0-9])?\.)+[A-Za-z]{2,63}", email)):
            raise ValueError("Enter a valid email address.")
        if not 1 <= len(subject) <= 120 or not 1 <= len(body) <= 2000:
            raise ValueError("Enter a subject and message within the displayed limits.")
        if not subject.isprintable() or "\x00" in body:
            raise ValueError("Remove control characters.")
        result = conn.exec_driver_sql("""
            INSERT INTO contact_messages(user_id,email,subject,body) VALUES (?,?,?,?)
        """, (actor.id, email, subject, body))
        auth._event(conn, "contact_saved", actor.id, f"message={result.lastrowid}")
    return contact_mail.notify(email, subject, body)


def backup(engine, token) -> bytes:
    """Snapshot committed SQLite state. Remove sessions from the private copy only."""
    auth.require(engine, token, PAGE)
    with TemporaryDirectory(dir=Path(engine.url.database).parent) as folder:
        path = Path(folder) / "snapshot.sqlite3"
        copy = sqlite3.connect(path)
        try:
            with engine.connect() as source:
                source.connection.driver_connection.backup(copy)
            copy.execute("PRAGMA secure_delete=ON")
            copy.execute("DELETE FROM sessions")
            copy.commit()
            if (copy.execute("PRAGMA integrity_check").fetchall() != [("ok",)]
                    or copy.execute("PRAGMA foreign_key_check").fetchone()):
                raise ValueError("Backup integrity check failed.")
        finally:
            copy.close()
        content = path.read_bytes()
    with _access(engine, token, True) as (conn, actor):
        auth._event(conn, "backup_created", actor.id)
    return content
