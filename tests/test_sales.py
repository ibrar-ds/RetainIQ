"""Live checkout and historical uploads using disposable SQLite databases."""

from concurrent.futures import ThreadPoolExecutor
import secrets
from threading import Barrier

import pytest

from app.db.database import engine_for, migrate
from app.services import auth, history_csv, inventory, sales

CUSTOMER = dict(name="Test Buyer", phone="012345678", location="Test City")
FIELDS = dict(name="Pen", category="Stationery", unit="piece", selling="150",
              reorder_level=2, lead_days=1)
CSV = (history_csv.TEMPLATE + "001,2020-01-01,01,Buyer,012345,City,P,2,150,250\n"
       "001,2020-01-01,01,Buyer,012345,City,B,1,100,250\n").encode()


@pytest.fixture
def shop(tmp_path):
    db = engine_for(tmp_path / "sales.sqlite3")
    migrate(db)
    password = secrets.token_urlsafe()
    auth.create_admin(db, "Owner", password)
    admin = auth.login(db, "Owner", password)
    auth.create_staff(db, admin, "Clerk", password)
    staff = auth.login(db, "Clerk", password)
    a = inventory.save(db, admin, dict(FIELDS, code="P", opening=5, cost="80"))
    b = inventory.save(db, staff, dict(FIELDS, code="B", opening=1, name="Book", selling="100"))
    yield db, admin, staff, a, b
    db.dispose()


def test_checkout_review_and_new_bill(shop):
    from streamlit.testing.v1 import AppTest

    db, _, staff, pid, _ = shop
    app = AppTest.from_string("""
import streamlit as st
from app.components.sales import render
render(st.session_state.engine, st.session_state.token)
""", default_timeout=30)
    app.session_state["engine"] = db
    app.session_state["token"] = staff
    app.run()
    app.radio[1].set_value("New customer").run()
    for label, value in [("Customer code *", "NEW1"), ("Full name *", "Test Buyer"), ("Phone *", "01234567")]:
        next(w for w in app.text_input if w.label == label).set_value(value)
    next(w for w in app.selectbox if w.label == "Location *").select("Islamabad")
    app.multiselect[0].set_value(["P", "B"]).run()

    def button(label):
        return next(b for b in app.button if b.label == label)

    def paid():
        return next(w for w in app.text_input if w.label == "Amount paid (£)")

    paid().set_value("251").run()
    assert app.warning and button("Save bill").disabled
    paid().set_value("invalid").run()
    assert app.error and button("Save bill").disabled
    button("Pay in full").click().run()
    assert paid().value == "250.00" and not button("Save bill").disabled
    assert inventory.ledger(db, staff, pid)[0]["balance"] == 5
    button("Save bill").click().run()
    assert not app.exception and app.session_state["receipt"]["balance"] == 0
    assert len(app.session_state["receipt"]["lines"]) == 2
    assert inventory.ledger(db, staff, pid)[0]["balance"] == 4
    button("New bill").click().run()
    assert not app.multiselect[0].value and paid().value == "0.00"


def test_partial_and_replay(shop):
    db, admin, staff, a, b = shop
    args = (db, staff, "same", "001", [(a, 2, 15000), (b, 1, 10000)], "250", "Card", CUSTOMER)
    receipt = sales.checkout(*args)
    assert (receipt["total"], receipt["paid"], receipt["balance"]) == (40000, 25000, 15000)
    assert sales.checkout(*args) == receipt
    with pytest.raises(ValueError, match="already used"):
        sales.checkout(db, staff, "same", "001", [(a, 1, 15000)], "0", "Cash")
    assert sales.find_customer(db, staff, "012345678") == {"code": "001", "name": "Test Buyer"}
    assert all("cost_pence" not in p for p in sales.products(db, staff))
    assert inventory.ledger(db, admin, a)[0]["balance"] == 3
    assert inventory.ledger(db, admin, b)[0]["balance"] == 0
    inventory.save(db, admin, dict(FIELDS, selling="180"), a)
    with db.connect() as conn:
        run = conn.exec_driver_sql
        assert run("SELECT balance_pence FROM receivables").scalar_one() == 15000
        assert run("SELECT total_pence FROM invoice_totals").scalar_one() == 40000
        assert run("SELECT method,amount_pence FROM payments").one() == ("Card", 25000)
        assert run("SELECT count(*) FROM stock_movements WHERE invoice_id IS NOT NULL").scalar() == 2
        assert run("SELECT count(*) FROM audit_events WHERE action='bill_saved'").scalar() == 1
    with pytest.raises(ValueError, match="Price changed"):
        sales.checkout(db, staff, "new", "001", [(a, 1, 15000)], "0", "Cash")
    paid = sales.checkout(db, admin, "paid", "001", [(a, 1, 18000)], "180", "Cash")
    assert paid["balance"] == 0


def test_rollback_after_first_movement(shop, monkeypatch):
    db, _, staff, a, b = shop
    move = inventory._movement

    def fail(*args, **kwargs):
        move(*args, **kwargs)
        raise RuntimeError("forced")

    monkeypatch.setattr(inventory, "_movement", fail)
    with pytest.raises(RuntimeError, match="forced"):
        sales.checkout(db, staff, "retry", "C", [(a, 1, 15000), (b, 1, 10000)], "25", "Cash", CUSTOMER)
    with db.connect() as conn:
        for table in ("customers", "invoices", "items", "payments", "checkouts"):
            assert not conn.exec_driver_sql(f"SELECT count(*) FROM {table}").scalar()
        assert conn.exec_driver_sql("SELECT count(*) FROM stock_movements").scalar() == 2
        assert conn.exec_driver_sql("SELECT count(*) FROM audit_events WHERE action='stock_adjusted'").scalar() == 2
    assert inventory.ledger(db, staff, a)[0]["balance"] == 5


def test_last_unit_race(shop):
    db, _, staff, _, b = shop
    ready = Barrier(2)

    def buy(key):
        ready.wait(timeout=10)
        try:
            return sales.checkout(db, staff, key, key, [(b, 1, 10000)], "100", "Cash", CUSTOMER)
        except ValueError as exc:
            assert "insufficient stock" in str(exc)
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(buy, ("C1", "C2")))
    assert sum(bool(r) for r in results) == 1
    assert inventory.ledger(db, staff, b)[0]["balance"] == 0
    with db.connect() as conn:
        assert conn.exec_driver_sql("SELECT count(*) FROM invoices").scalar() == 1


def test_validation_and_blocking(shop):
    db, admin, staff, a, b = shop
    for qty, paid in [(0, "0"), (-1, "0"), (6, "0"), (1, "151"), (1, "-1")]:
        with pytest.raises(ValueError):
            sales.checkout(db, staff, "x", "C", [(a, qty, 15000)], paid, "Cash", CUSTOMER)
    inventory.deactivate(db, admin, b)
    with pytest.raises(ValueError):
        sales.checkout(db, staff, "x", "C", [(b, 1, 10000)], "0", "Cash", CUSTOMER)
    sales.checkout(db, staff, "x", "C", [(a, 1, 15000)], "0", "Cash", CUSTOMER)
    with db.begin() as conn:
        conn.exec_driver_sql("UPDATE customers SET blocked=1,block_reason='test'")
        assert conn.exec_driver_sql("SELECT count(*) FROM payments").scalar() == 0
    assert sales.find_customer(db, staff, "C") is None
    with pytest.raises(ValueError, match="unavailable"):
        sales.checkout(db, staff, "y", "C", [(a, 1, 15000)], "0", "Cash")
    with pytest.raises(PermissionError):
        sales.checkout(db, "invalid", "z", "C", [(a, 1, 15000)], "0", "Cash")


def test_csv_preview_repeat_and_errors(shop):
    db, admin, staff, a, _ = shop
    process = history_csv.process
    with pytest.raises(PermissionError):
        process(db, "invalid", CSV)
    for bad in (b"wrong,column", CSV.replace(b"2020-01-01", b"invalid"),
                CSV.replace(b",2,150", b",-1,150"), CSV.replace(b",250", b",500"),
                CSV.replace(b",100,", b",0,"), b"\xff"):
        assert process(db, staff, bad, commit=True)["errors"]
    assert "Line 2" in process(db, admin, CSV.replace(b",2,150", b",0,150"))["errors"][0]
    assert process(db, admin, CSV)["preview"][0]["Total (£)"] == 400
    assert "preview" not in process(db, staff, CSV)
    assert process(db, staff, CSV, commit=True)["new"] == 1
    assert process(db, staff, CSV, commit=True)["new"] == 0
    assert process(db, admin, CSV.replace(b",150,", b",151,"), commit=True)["errors"]
    with db.connect() as conn:
        run = conn.exec_driver_sql
        assert run("SELECT number,paid_pence FROM csv_invoices").one() == ("001", 25000)
        assert run("SELECT count(*) FROM csv_items").scalar() == 2
        assert run("SELECT count(*) FROM receivables").scalar() == 0
        assert run("SELECT count(*) FROM payments").scalar() == 0
    assert inventory.ledger(db, staff, a)[0]["balance"] == 5
