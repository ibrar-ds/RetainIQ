"""Ledger regressions use disposable accounts and synthetic bills."""

from datetime import date
import secrets

import pytest

from app.db.database import engine_for, migrate
from app.services import auth, customers as ledger, history_csv, inventory, sales


@pytest.fixture
def shop(tmp_path):
    engine = engine_for(tmp_path / "ledger.sqlite3")
    migrate(engine)
    secret = secrets.token_urlsafe()
    auth.create_admin(engine, "Owner", secret)
    admin = auth.login(engine, "Owner", secret)
    auth.create_staff(engine, admin, "Clerk", secret)
    staff = auth.login(engine, "Clerk", secret)
    pid = inventory.save(engine, admin, dict(code="01", name="Bag", category="Travel",
        unit="piece", opening=20, selling="10", reorder_level=1, lead_days=1))
    details = dict(name="Test Buyer", phone="0123 456789", location="City")
    bill = sales.checkout(engine, staff, "first", "A1", [(pid, 3, 1000)], "10", "Cash", details)
    yield engine, admin, staff, bill["number"], pid
    engine.dispose()


def test_ranking_opens_selected_account(shop):
    from streamlit.testing.v1 import AppTest

    db, admin, _, _, pid = shop
    sales.checkout(db, admin, "second", "A10", [(pid, 1, 1000)], "10", "Cash",
                   dict(name="Second Buyer", phone="0123 987654", location="City"))
    app = AppTest.from_string("""
import streamlit as st
from app.components.customers import render
render(st.session_state.db, st.session_state.token)
""", default_timeout=30)
    app.session_state["db"] = db
    app.session_state["token"] = admin
    app.run()
    app.button(key="open_ledger_live_2").click().run()
    assert not app.exception and app.radio[0].value == "Customer ledger"
    assert app.selectbox[1].value == "A10"
    assert app.metric[0].label == "Net purchases" and app.metric[3].label == "Bill total"
    assert app.metric[-1].value == "£0.00"
    assert not any(b.label == "Record payment" for b in app.button)
    app.radio[0].set_value("Top customers").run()
    app.button(key="open_ledger_live_1").click().run()
    assert app.selectbox[1].value == "A1"
    assert app.metric[-1].value == "£20.00"


def test_ledger(shop):
    db, admin, staff, number, pid = shop
    for query in ("a1", "BUY", "123456"):
        assert ledger.search(db, admin, "live", query)[0]["code"] == "A1"
    sales.checkout(db, staff, "second", "A1", [(pid, 2, 1000)], "0", "Cash")
    args = db, admin, number, "5", "Cash", "request-1"
    first = ledger.settle(*args, expected_due=2000)
    assert ledger.settle(*args, expected_due=2000) == first
    with pytest.raises(ValueError, match="already used"):
        ledger.settle(db, admin, number, "6", "Cash", "request-1")
    with pytest.raises(ValueError, match="changed"):
        ledger.settle(db, admin, number, "5", "Cash", "request-2", expected_due=2000)
    for invalid in ("15.01", "0", "-1"):
        with pytest.raises(ValueError):
            ledger.settle(db, admin, number, invalid, "Cash", "request-2")
    result = ledger.account(db, admin, "live", "A1")
    assert (result["total"], result["paid"], result["due"]) == (5000, 1500, 3500)
    assert sum(b["due"] for b in result["bills"]) == result["due"]
    assert ledger.bills(db, admin, "live", status="Partial")[0]["due"] == 1500
    ledger.settle(db, admin, number, "15", "Card", "request-2")
    bill = ledger.detail(db, admin, "live", number)
    assert bill["status"] == "Paid" and bill["due"] == 0
    assert sum(i["amount"] for i in bill["items"]) == sum(
        p["amount_pence"] for p in bill["payments"]) == 3000
    with db.connect() as conn:
        assert conn.exec_driver_sql("SELECT sum(balance_pence) FROM receivables").scalar() == 2000
        assert conn.exec_driver_sql("SELECT count(*) FROM audit_events WHERE action='payment_recorded'").scalar() == 2


def test_block_and_restore(shop):
    db, admin, staff, number, pid = shop
    before = ledger.detail(db, admin, "live", number)
    with pytest.raises(ValueError):
        ledger.set_blocked(db, admin, "live", "A1", True, " ")
    ledger.set_blocked(db, admin, "live", "A1", True, "Review")
    assert ledger.search(db, admin, "live", blocked=True)[0]["block_reason"] == "Review"
    assert not ledger.search(db, admin, "live")
    assert not ledger.bills(db, admin, "live")
    assert not ledger.top(db, admin, "live", "All time", date(2099, 1, 1))
    assert sales.find_customer(db, staff, "A1") is None
    with pytest.raises(ValueError):
        ledger.account(db, admin, "live", "A1")
    with pytest.raises(ValueError):
        ledger.detail(db, admin, "live", number)
    with pytest.raises(ValueError):
        ledger.settle(db, admin, number, "10", "Cash", "ref")
    with pytest.raises(ValueError):
        sales.checkout(db, staff, "blocked", "A1", [(pid, 1, 1000)], "0", "Cash")
    ledger.set_blocked(db, admin, "live", "A1", False, "Resolved")
    assert ledger.detail(db, admin, "live", number) == before
    assert sales.find_customer(db, staff, "A1")["code"] == "A1"
    with db.connect() as conn:
        reasons = conn.exec_driver_sql("SELECT details FROM audit_events WHERE action LIKE 'customer_%'").scalars().all()
        assert "Review" in reasons[0] and "Resolved" in reasons[1]


def test_staff_denied(shop):
    db, _, staff, number, _ = shop
    for fn, args in [
        (ledger.search, ("live",)), (ledger.account, ("live", "A1")),
        (ledger.bills, ("live",)), (ledger.detail, ("live", number)),
        (ledger.top, ("live", "All time", date.today())),
        (ledger.set_blocked, ("live", "A1", True, "Test")),
        (ledger.settle, (number, "10", "Cash", "ref")),
    ]:
        with pytest.raises(PermissionError):
            fn(db, staff, *args)


def test_calendar_and_source_isolation(shop):
    db, admin, _, _, _ = shop
    dates = ["2023-11-30", "2023-12-01", "2023-12-31", "2024-01-01",
             "2024-02-29", "2024-03-01"]
    data = history_csv.TEMPLATE + "".join(
        f"{i},{day},A1,Buyer,,,Bag,1,{i},0\n" for i, day in enumerate(dates, 1))
    assert history_csv.process(db, admin, data.encode(), commit=True)["new"] == 6
    for cutoff, values in [(date(2024, 1, 1), (400, 500, 400, 1000)),
                           (date(2024, 2, 29), (500, 400, 900, 1500))]:
        assert tuple(ledger.top(db, admin, "csv", period, cutoff)[0]["total"]
                     for period in ledger.PERIODS) == values
    assert ledger.detail(db, admin, "csv", "4")["items"][0]["amount"] == 400
    with pytest.raises(ValueError):
        ledger.settle(db, admin, "4", "1", "Cash", "csv")
    ledger.set_blocked(db, admin, "csv", "A1", True, "Review")
    assert not ledger.bills(db, admin, "csv")
    assert ledger.search(db, admin, "live")
    ledger.set_blocked(db, admin, "csv", "A1", False, "Resolved")
    assert ledger.account(db, admin, "csv", "A1")["total"] == 2100


def test_workbook_unknown_and_refunds(shop):
    db, admin, _, _, _ = shop
    with db.begin() as conn:
        run = conn.exec_driver_sql
        cid = run("INSERT INTO customers(source,code) VALUES ('retail_ii','001')").lastrowid
        pid = run("INSERT INTO products(source,code) VALUES ('retail_ii','01')").lastrowid
        for row, qty in [(2, 3), (3, -1)]:
            inv = run("""INSERT INTO invoices(source,number,customer_id,issued_at,country)
                         VALUES ('retail_ii',?,?,'2011-12-09 23:59:59','UK')""", (str(row), cid)).lastrowid
            run("""INSERT INTO items(source,invoice_id,product_id,sheet,source_row,sold_at,
                   quantity,unit_millipounds,amount_pence)
                   VALUES ('retail_ii',?,?,1,?,'2011-12-09',?,1000,?)""",
                (inv, pid, row, qty, qty * 100))
    result = ledger.account(db, admin, "retail_ii", "001")
    assert result["paid"] is None and result["due"] is None and result["total"] == 200
    assert result["profile"]["name"] is None
    ranking = ledger.top(db, admin, "retail_ii", "This month", date(2011, 12, 9))
    assert ranking[0]["total"] == 200 and ranking[0]["paid"] is None
