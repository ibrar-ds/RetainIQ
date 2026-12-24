"""Admin operations and restore tests use disposable SQLite files."""

from datetime import date
import json
import secrets
import sqlite3

import pytest
from streamlit.testing.v1 import AppTest

from app.db.database import engine_for, migrate
from app.db.audit import inspect_database
from app.services import admin, auth, churn, forecast, inventory, sales, toolbar


@pytest.fixture
def shop(tmp_path):
    db = engine_for(tmp_path / "shop.sqlite3")
    migrate(db)
    secret = secrets.token_urlsafe()
    auth.create_admin(db, "Owner", secret)
    owner = auth.login(db, "Owner", secret)
    auth.create_staff(db, owner, "Clerk", secret)
    staff = auth.login(db, "Clerk", secret)
    yield db, owner, staff, secret
    db.dispose()


def test_toolbar_scope_and_live_alerts(shop):
    db, owner, staff, secret = shop
    assert toolbar.summary(db, owner)["count"] == 0
    assert toolbar.summary(db, owner)["settings"]["chart"] == "Pie"
    with db.begin() as conn:
        conn.exec_driver_sql("INSERT INTO settings VALUES (?,?)",
                             ("toolbar:1", json.dumps({"chart": "Area", "period": "Year"})))
    assert toolbar.summary(db, owner)["settings"] == dict(toolbar.DEFAULTS, period="Year")
    with pytest.raises(ValueError):
        toolbar.save(db, owner, **dict(toolbar.DEFAULTS, chart="Area"))
    fields = dict(category="Office", name="Pen", unit="piece", selling="3",
                  reorder_level=2, lead_days=1)
    for code, stock in (("HIGH", 5), ("LOW", 2), ("EMPTY", 0)):
        inventory.save(db, owner, dict(fields, code=code, opening=stock))
    info = toolbar.summary(db, staff)
    assert [p["code"] for p in info["products"]] == ["EMPTY", "LOW"]
    assert all("selling_pence" not in p for p in info["products"])
    toolbar.save(db, staff, period="Week", chart="Line", compare=False, low=False)
    again = auth.login(db, "Clerk", secret)
    prefs = toolbar.summary(db, again)
    assert prefs["settings"] == dict(period="Week", chart="Line", compare=False, low=False)
    assert prefs["count"] == 1 and prefs["products"][0]["code"] == "EMPTY"
    assert toolbar.summary(db, owner)["settings"] == dict(toolbar.DEFAULTS, period="Year")
    assert toolbar.summary(db, owner)["count"] == 2
    assert all(e["username"] == "Clerk" for e in toolbar.recent(db, staff))
    events = toolbar.recent(db, owner)
    assert any(e["username"] == "Clerk" for e in events)
    assert any(e["action"] == "product_created" for e in events)
    assert all(set(e) == {"username", "recorded_at", "action"} for e in events)
    with pytest.raises(ValueError):
        toolbar.save(db, owner, **dict(toolbar.DEFAULTS, chart="invalid"))
    auth.logout(db, staff)
    for fn in (toolbar.recent, toolbar.summary):
        with pytest.raises(PermissionError):
            fn(db, staff)
    with pytest.raises(PermissionError):
        toolbar.save(db, staff, **toolbar.DEFAULTS)


def test_account_directory_and_activity(shop):
    db, owner, _, _ = shop
    with db.begin() as conn:
        conn.exec_driver_sql("""INSERT INTO contact_messages(user_id,email,subject,body)
                             VALUES (2,'user@example.test','Demo','Example message')""")
    app = AppTest.from_string("""
import streamlit as st
from app.components.administration import render
render(st.session_state.db, st.session_state.owner, lambda *args, **kwargs: None)
""", default_timeout=30)
    app.session_state["db"] = db
    app.session_state["owner"] = owner
    app.run()
    assert not app.exception and [m.value for m in app.metric] == ["2", "1", "1", "0"]
    assert any(t.value == "Example message" for t in app.text)
    assert app.dataframe[0].value.iloc[1]["Account"] == "You"
    app.checkbox[0].uncheck()
    next(b for b in app.button if b.label == "Update account").click().run()
    assert not app.exception and [m.value for m in app.metric] == ["2", "1", "0", "1"]
    search = next(w for w in app.text_input if w.label.startswith("Search this page"))
    search.set_value("user updated").run()
    assert app.dataframe[1].value["Action"].tolist() == ["user_updated"]


def test_admin(shop):
    db, owner, staff, secret = shop
    users = admin.overview(db, owner)["users"]
    assert all("password_hash" not in row for row in users)
    for action in (lambda: admin.overview(db, staff), lambda: admin.backup(db, staff),
                   lambda: admin.save(db, staff, **admin.DEFAULTS),
                   lambda: admin.update_user(db, staff, 2, "Admin", True)):
        with pytest.raises(PermissionError):
            action()
    for role, active in [("Admin", False), ("Staff", True)]:
        with pytest.raises(ValueError, match="active Admin"):
            admin.update_user(db, owner, 1, role, active)
    admin.update_user(db, owner, 2, "Admin", True)
    with pytest.raises(PermissionError):
        admin.overview(db, staff)
    second = auth.login(db, "Clerk", secret)
    admin.update_user(db, second, 1, "Staff", False)
    assert auth.login(db, "Owner", secret) is None
    fresh = secrets.token_urlsafe()
    admin.update_user(db, second, 1, "Staff", True, fresh)
    assert auth.login(db, "Owner", secret) is None
    assert auth.login(db, "Owner", fresh)
    assert fresh not in str(admin.overview(db, second))


def test_preferences_and_freshness(shop, tmp_path, monkeypatch):
    db, owner, staff, _ = shop
    for key, value in [("lead_days", -1), ("low_stock", 1.5), ("horizon", 0),
                       ("horizon", True), ("app_date", date(2020, 1, 1))]:
        with pytest.raises(ValueError):
            admin.save(db, owner, **{**admin.DEFAULTS, key: value})
    assert admin.preferences(db, staff) == admin.DEFAULTS
    monkeypatch.setattr(churn, "MODELS", tmp_path / "models" / "h90")
    folder = churn.MODELS / "exampleZ"
    folder.mkdir(parents=True)
    for file in ("report.json", "pipeline.joblib"):
        (folder / file).touch()
    with db.begin() as conn:
        run = conn.exec_driver_sql
        meta = dict(cutoff="2011-12-09", latest=None)
        assert forecast._current(run, "retail_ii", meta)
        state = dict(cutoff=meta["cutoff"], version=folder.name,
                     stamp=churn._stamp(conn, "retail_ii", folder))
        run("INSERT INTO settings VALUES ('churn:retail_ii',?)", (json.dumps(state),))
    assert not churn.snapshot(db, owner, "retail_ii")["stale"]
    admin.save(db, owner, **dict(admin.DEFAULTS, horizon=60))
    snapshot = churn.snapshot(db, owner, "retail_ii")
    assert snapshot["stale"] and not snapshot["ready"]
    settings = dict(horizon=90, low_stock=12, lead_days=3, app_date=date(2011, 12, 8))
    admin.save(db, owner, **settings)
    assert churn.snapshot(db, owner, "retail_ii")["stale"]
    db.dispose()
    reopened = engine_for(tmp_path / "shop.sqlite3")
    assert admin.preferences(reopened, owner) == settings
    with reopened.connect() as conn:
        assert not forecast._current(conn.exec_driver_sql, "retail_ii", meta)
    reopened.dispose()


def test_restore(shop, tmp_path):
    db, owner, staff, _ = shop
    pid = inventory.save(db, owner, dict(code="001", name="Bag", category="Travel",
        unit="piece", opening=20, selling="10", reorder_level=1, lead_days=1))
    sales.checkout(db, staff, "sale", "001", [(pid, 3, 1000)], "10", "Cash",
                   dict(name="Buyer", phone="0123456789", location="City"))
    query = """SELECT (SELECT sum(stock) FROM products), (SELECT sum(amount_pence) FROM items),
               (SELECT sum(amount_pence) FROM payments), (SELECT sum(balance_pence) FROM receivables),
               (SELECT count(*) FROM invoices)"""
    with db.connect() as conn:
        totals = tuple(conn.exec_driver_sql(query).one())
    assert totals == (17, 3000, 1000, 2000, 1)
    restored = tmp_path / "restored.sqlite3"
    restored.write_bytes(admin.backup(db, owner))
    assert not any(inspect_database(restored, backup=True).values())
    assert inspect_database(tmp_path / "shop.sqlite3", backup=True)["Sessions in backup"] == 2
    copy = sqlite3.connect(restored.as_uri()+"?mode=ro", uri=True)
    try:
        assert copy.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        assert not copy.execute("PRAGMA foreign_key_check").fetchall()
        assert copy.execute(query).fetchone() == totals
        assert copy.execute("SELECT count(*) FROM sessions").fetchone() == (0,)
    finally:
        copy.close()
    assert auth.require(db, staff, "Dashboard").role == "Staff"
    assert admin.overview(db, owner)["events"][0]["Action"] == "backup_created"


def test_help(shop, monkeypatch, tmp_path):
    monkeypatch.setattr(admin.contact_mail, "ROOT", tmp_path)
    db, owner, staff, _ = shop
    for fields in [("bad", "Subject", "Hello"), ("a@x.test", " ", "Hello"),
                   ("a@x.test", "Subject", ""), ("a@x.test", "S", "x"*2001)]:
        with pytest.raises(ValueError):
            admin.contact(db, staff, *fields)
    with pytest.raises(PermissionError):
        admin.contact(db, "invalid", "a@x.test", "Subject", "Hello")
    app = AppTest.from_string("""
import streamlit as st
from app.components.administration import help_center
help_center(st.session_state.engine, st.session_state.token)
""")
    app.session_state["engine"] = db
    app.session_state["token"] = staff
    app.run()
    assert not app.exception
    assert {b.label for b in app.button if (b.key or "").startswith("guide_")} == (
        auth.SHARED - {"Dashboard", "Help Center"})
    app.button(key="guide_Inventory").click().run()
    assert app.session_state["page"] == "Inventory"
    app.text_input[0].set_value("Monday").run()
    assert [e.label for e in app.expander] == ["What does lead time mean?"]
    app.text_input[0].set_value("support messages").run()
    assert not app.expander and app.info
    next(b for b in app.button if b.label == "Save local message").click().run()
    assert app.error and not admin.overview(db, owner)["messages"]
    next(w for w in app.text_input if w.label == "Your email").set_value("a@x.test")
    next(w for w in app.selectbox if w.label == "Subject").select("General question")
    app.text_area[0].set_value("Private example")
    next(b for b in app.button if b.label == "Save local message").click().run()
    assert "No email" in app.success[0].value
    view = admin.overview(db, owner)
    assert view["messages"][0]["Message"] == "Private example"
    assert "Private example" not in str(view["events"])
    app.session_state["token"] = owner
    app.run()
    assert app.button(key="guide_Reports")
    assert [e.label for e in app.expander] == ["Where are the support messages?"]


def test_contact_mail(shop, monkeypatch, tmp_path):
    from unittest.mock import MagicMock

    db, owner, staff, _ = shop
    mail = admin.contact_mail
    monkeypatch.setattr(mail, "ROOT", tmp_path)
    smtp = MagicMock()
    monkeypatch.setattr(mail.smtplib, "SMTP_SSL", smtp)
    args = db, staff, "visitor@example.org", "Question", "Hello"
    assert admin.contact(*args) == "local"
    smtp.assert_not_called()
    (tmp_path / ".env").write_text("RETAINIQ_CONTACT_GMAIL=example@gmail.com\n"
                                   "RETAINIQ_GMAIL_APP_PASSWORD=fake test only demo\n")
    assert mail.enabled()
    client = smtp.return_value.__enter__.return_value
    client.send_message.return_value = {}
    assert admin.contact(*args) == "accepted"
    client.login.assert_called_once_with("example@gmail.com", "faketestonlydemo")
    message = client.send_message.call_args.args[0]
    assert message["Reply-To"] == args[2]
    assert message["To"] == message["From"] == "example@gmail.com"
    assert client.send_message.call_args.kwargs["to_addrs"] == ["example@gmail.com"]
    client.login.side_effect = mail.smtplib.SMTPAuthenticationError(535, b"test")
    assert admin.contact(*args) == "failed"
    assert len(admin.overview(db, owner)["messages"]) == 3
    assert client.send_message.call_count == 1
