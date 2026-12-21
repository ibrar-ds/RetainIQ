"""Authentication checks on disposable accounts only."""

import secrets

import bcrypt
import pytest

from app.db.database import engine_for, migrate
from app.services import auth


@pytest.fixture
def accounts(tmp_path):
    engine = engine_for(tmp_path / "auth.sqlite3")
    migrate(engine)
    password = secrets.token_urlsafe()
    assert auth.needs_setup(engine)
    auth.create_admin(engine, "Owner", password)
    assert not auth.needs_setup(engine)
    token = auth.login(engine, "owner", password)
    assert token
    yield engine, password, token
    engine.dispose()


def test_bootstrap_storage_and_logout(accounts):
    db, password, token = accounts
    with pytest.raises(PermissionError):
        auth.create_admin(db, "another", password)
    assert auth.login(db, "Owner", "incorrect") is None
    assert auth.login(db, "unknown", password) is None
    with db.connect() as conn:
        hashed = conn.exec_driver_sql("SELECT password_hash FROM users").scalar_one()
        assert bcrypt.checkpw(password.encode(), hashed.encode())
        assert password not in hashed
        assert token not in conn.exec_driver_sql("SELECT token_digest FROM sessions").scalar_one()
    other = auth.login(db, "Owner", password)
    auth.logout(db, token)
    with pytest.raises(PermissionError):
        auth.require(db, token, "Dashboard")
    assert auth.require(db, other, "Revenue").role == "Admin"
    with db.connect() as conn:
        events = conn.exec_driver_sql("SELECT action, details FROM audit_events").all()
        assert {"login", "login_failed", "logout", "access_denied"} <= {e.action for e in events}
        assert password not in str(events) and hashed not in str(events) and token not in str(events)


def test_permissions_and_session_revocation(accounts):
    db, password, admin = accounts
    auth.create_staff(db, admin, "staff", password)
    staff = auth.login(db, "staff", password)
    for page in auth.SHARED:
        assert auth.require(db, staff, page).role == "Staff"
    for page in ("Revenue", "Customers and bills", "Churn risk", "Reports",
                 "Users and settings", "cost", "unknown"):
        with pytest.raises(PermissionError):
            auth.require(db, staff, page)
    for token in (staff, "", "invalid"):
        with pytest.raises(PermissionError):
            auth.create_staff(db, token, "other", password)
    with db.begin() as conn:
        conn.exec_driver_sql("UPDATE users SET role='Admin' WHERE username='staff'")
    with pytest.raises(PermissionError):
        auth.require(db, staff, "Dashboard")
    fresh = auth.login(db, "staff", password)
    assert auth.require(db, fresh, "Reports").role == "Admin"
    with db.begin() as conn:
        conn.exec_driver_sql("UPDATE users SET active=0 WHERE username='staff'")
    assert auth.login(db, "staff", password) is None
    with pytest.raises(PermissionError):
        auth.require(db, fresh, "Reports")
    with db.begin() as conn:
        conn.exec_driver_sql("UPDATE users SET active=1 WHERE username='staff'")
    with pytest.raises(PermissionError):
        auth.require(db, fresh, "Dashboard")


def test_expiry_and_password_limits(accounts, monkeypatch):
    db, _, token = accounts
    for password in ("short", "é" * 37):
        with pytest.raises(ValueError):
            auth.create_staff(db, token, "cashier", password)
    later = auth.time.time() + auth.SESSION_SECONDS + 1
    monkeypatch.setattr(auth.time, "time", lambda: later)
    with pytest.raises(PermissionError):
        auth.require(db, token, "Dashboard")
