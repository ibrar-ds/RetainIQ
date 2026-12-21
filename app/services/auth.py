"""Local accounts and per-session authorization. Never cache identities or queries."""

from dataclasses import dataclass
from hashlib import sha256
import re
import secrets
import time

import bcrypt
from sqlalchemy.engine import Engine

SHARED = frozenset({"Dashboard", "Inventory", "Sales entry", "Forecast",
                    "Inventory insights", "Help Center"})
ADMIN = SHARED | {"Revenue", "Customers and bills", "Reports", "Churn risk",
                  "Users and settings"}
SESSION_SECONDS = 8 * 3600


@dataclass(frozen=True)
class Account:
    id: int
    username: str
    role: str

    @property
    def pages(self):
        return ADMIN if self.role == "Admin" else SHARED


def _digest(token: str) -> str:
    return sha256(token.encode()).hexdigest()


def _event(conn, action, user_id=None, details=None):
    conn.exec_driver_sql(
        "INSERT INTO audit_events(action,user_id,details) VALUES (?,?,?)",
        (action, user_id, details),
    )


def _account(conn, token: str):
    row = conn.exec_driver_sql("""
        SELECT u.id,u.username,u.role FROM users u JOIN sessions s ON s.user_id=u.id
        WHERE s.token_digest=? AND s.expires_at>? AND u.active=1
    """, (_digest(token), int(time.time()))).first()
    return Account(*row) if row else None


def _new_credentials(username: str, password: str):
    name = username.strip()
    if not re.fullmatch(r"[a-zA-Z0-9_.-]{3,40}", name):
        raise ValueError("Use 3–40 letters, digits, dots, underscores or hyphens.")
    if len(password) < 12 or len(password.encode()) > 72 or not password.strip():
        raise ValueError("Use at least 12 characters and at most 72 UTF-8 bytes.")
    return name, bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def needs_setup(engine: Engine) -> bool:
    with engine.connect() as conn:
        return conn.exec_driver_sql("SELECT 1 FROM users LIMIT 1").first() is None


def create_admin(engine: Engine, username: str, password: str) -> None:
    """Serialize the first-run check and insert so only one bootstrap can win."""
    with engine.begin() as conn:
        conn.exec_driver_sql("BEGIN IMMEDIATE")
        if conn.exec_driver_sql("SELECT 1 FROM users LIMIT 1").first():
            raise PermissionError("Setup already completed.")
        result = conn.exec_driver_sql(
            "INSERT INTO users(username,password_hash,role) VALUES (?,?,'Admin')",
            _new_credentials(username, password),
        )
        _event(conn, "admin_created", result.lastrowid)


def login(engine: Engine, username: str, password: str) -> str | None:
    """Bind an opaque token to the current account state after bcrypt verification."""
    with engine.connect() as conn:
        row = conn.exec_driver_sql(
            "SELECT id,password_hash FROM users WHERE username=?", (username.strip(),)
        ).first()
    raw = password.encode()
    valid = False
    if row and len(raw) <= 72:
        valid = bcrypt.checkpw(raw, row.password_hash.encode())
    else:
        bcrypt.hashpw(b"invalid", bcrypt.gensalt())
    with engine.begin() as conn:
        now = int(time.time())
        conn.exec_driver_sql("DELETE FROM sessions WHERE expires_at<=?", (now,))
        if valid and conn.exec_driver_sql(
            "SELECT 1 FROM users WHERE id=? AND active=1 AND password_hash=?", tuple(row)
        ).first():
            token = secrets.token_urlsafe(32)
            conn.exec_driver_sql("INSERT INTO sessions VALUES (?,?,?)",
                                 (_digest(token), row.id, now + SESSION_SECONDS))
            _event(conn, "login", row.id)
            return token
        _event(conn, "login_failed", row.id if row else None)
    return None


def logout(engine: Engine, token: str) -> None:
    with engine.begin() as conn:
        user = _account(conn, token)
        conn.exec_driver_sql("DELETE FROM sessions WHERE token_digest=?", (_digest(token),))
        if user:
            _event(conn, "logout", user.id)


def require(engine: Engine, token: str, page: str) -> Account:
    """Deny unknown pages and resolve current permissions from SQLite on every call."""
    with engine.begin() as conn:
        user = _account(conn, token)
        if user and page in user.pages:
            return user
        _event(conn, "access_denied", user.id if user else None,
               page if page in ADMIN else "unknown")
    raise PermissionError("Access denied.")


def create_staff(engine: Engine, token: str, username: str, password: str) -> None:
    """Require a current Admin in the same transaction that creates the account."""
    with engine.begin() as conn:
        conn.exec_driver_sql("BEGIN IMMEDIATE")
        actor = _account(conn, token)
        if actor and actor.role == "Admin":
            name, hashed = _new_credentials(username, password)
            if conn.exec_driver_sql("SELECT 1 FROM users WHERE username=?", (name,)).first():
                raise ValueError("Username already in use.")
            result = conn.exec_driver_sql(
                "INSERT INTO users(username,password_hash,role) VALUES (?,?,'Staff')",
                (name, hashed),
            )
            _event(conn, "staff_created", actor.id, f"account={result.lastrowid}")
            return
        _event(conn, "access_denied", actor.id if actor else None, "create_staff")
    raise PermissionError("Access denied.")
