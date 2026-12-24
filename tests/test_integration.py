"""Single disposable shop from bootstrap through payment, prediction and restore."""

from datetime import date
from io import BytesIO
import json
from pathlib import Path
import secrets
import sqlite3
from statistics import median
from time import perf_counter

import joblib
import numpy as np
from openpyxl import load_workbook
import pytest
import sklearn
from streamlit.testing.v1 import AppTest

from app.components.shell import PAGES
from app.db import database
from app.db.audit import inspect_database
from app.ml.features import FEATURES
from app.ml.train_churn import fit
from app.ml.train_forecast import train
from app.services import admin, analytics, auth, churn, contact_mail, customers
from app.services import forecast, insights, inventory, reports, sales


def _demo_model(folder):
    folder.mkdir(parents=True)
    meta = dict(run_id=folder.name, selected="logistic",
                versions={"scikit-learn": sklearn.__version__},
                metadata=dict(horizon_days=90, features=FEATURES))
    (folder / "report.json").write_text(json.dumps(meta), encoding="utf-8")
    x = np.random.default_rng(42).normal(size=(16, len(FEATURES)))
    joblib.dump(fit("logistic", x, np.arange(16) % 2), folder / "pipeline.joblib")


@pytest.fixture
def demo(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATABASE", tmp_path / "demo.sqlite3")
    monkeypatch.setattr(churn, "MODELS", tmp_path / "churn" / "h90")
    monkeypatch.setattr(forecast, "FOLDER", tmp_path / "forecast")
    monkeypatch.setattr(contact_mail, "ROOT", tmp_path)
    monkeypatch.setenv("RETAINIQ_WORKBOOK", str(tmp_path / "missing.xlsx"))
    db = database.engine_for(database.DATABASE)
    database.migrate(db)
    secret = secrets.token_urlsafe()
    auth.create_admin(db, "Owner", secret)
    owner = auth.login(db, "Owner", secret)
    auth.create_staff(db, owner, "Clerk", secret)
    clerk = auth.login(db, "Clerk", secret)
    _demo_model(churn.MODELS / "syntheticZ")
    yield db, owner, clerk
    db.dispose()


def test_shop_journey(demo, tmp_path):
    db, owner, clerk = demo
    admin.save(db, owner, **dict(admin.DEFAULTS, low_stock=3, lead_days=2))
    fields = dict(category="Home", unit="piece", opening=5, reorder_level=3, lead_days=2)
    cup, bag = [inventory.save(db, owner, dict(fields, code=name, name=name, selling="10"))
                for name in ("CUP", "BAG")]
    cart = [(cup, 2, 1000), (bag, 1, 1000)]
    bill = sales.checkout(db, clerk, "demo", "001", cart, "20", "Cash",
                          dict(name="Buyer", phone="0123456789", location="City"))
    assert bill["balance"] == 1000
    assert customers.account(db, owner, "live", "001")["due"] == 1000
    assert len(inventory.catalogue(db, clerk, status="Low")) == 1
    with db.connect() as conn:
        day = date.fromisoformat(conn.exec_driver_sql("SELECT date(issued_at) FROM invoices").scalar())
    figures = analytics.report(db, owner, "live", day, "Today")["current"]
    assert (figures["revenue"], figures["orders"], figures["new"]) == (3000, 1, 1)
    assert "revenue" not in analytics.report(db, clerk, "live", day, "Today")["current"]
    customers.settle(db, owner, bill["number"], "10", "Card", "pay", expected_due=1000)
    assert customers.account(db, owner, "live", "001")["due"] == 0
    customers.set_blocked(db, owner, "live", "001", True, "Review")
    with pytest.raises(ValueError):
        sales.checkout(db, clerk, "blocked", "001", cart, "0", "Cash")
    assert not reports.preview(db, owner, reports.Filters("Customer ledger", "live"))
    customers.set_blocked(db, owner, "live", "001", False, "Resolved")
    train(db, "live", forecast.FOLDER)
    assert all(ok for ok, _ in forecast.refresh_predictions(db, owner, "live"))
    assert churn.snapshot(db, owner, "live")["rows"][0]["code"] == "001"
    assert len(forecast.snapshot(db, clerk, "live")["dates"]) == 30
    items = insights.report(db, clerk, "live")["rows"]
    assert sum(r["stock"] for r in items) == 7 and all("abc" not in r for r in items)
    exported = reports.download(db, owner, reports.Filters("Customer ledger", "live"), "xlsx")
    book = load_workbook(BytesIO(exported))
    assert list(book.active.values)[1][-4:] == (30, 30, 0, "Paid")
    book.close()
    admin.contact(db, clerk, "demo@example.org", "Check", "Test message")
    restored = tmp_path / "restore.sqlite3"
    restored.write_bytes(admin.backup(db, owner))
    copy = sqlite3.connect(restored.as_uri()+"?mode=ro", uri=True)
    try:
        assert copy.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        for table, count in [("forecasts", 90), ("predictions", 1), ("invoices", 1),
                             ("contact_messages", 1), ("sessions", 0)]:
            assert copy.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == count
    finally:
        copy.close()


def test_busy_shop_reconciliation(demo, tmp_path):
    """Check 100 two-line bills against independent stock and customer totals."""
    db, owner, clerk = demo
    products = []
    for i in range(50):
        opening = 6 if i < 10 else 8 if i < 20 else 20
        fields = dict(code=f"P{i:02}", name=f"Product {i}", unit="piece", category="Home",
                      opening=opening, reorder_level=2, lead_days=3, selling=str(1+i%5), cost="0.50")
        products.append(inventory.save(db, owner, fields))
    purchases, payments = [0]*30, [0]*30
    for i in range(100):
        buyer, first, second = i % 30, i % 50, (i+1) % 50
        details = (dict(name=f"Buyer {buyer}", phone=f"000000{buyer:04}", location="Demo")
                   if i < 30 else None)
        cart = [(products[first], 1, 100*(1+first%5)), (products[second], 2, 100*(1+second%5))]
        total = cart[0][2] + 2*cart[1][2]
        paid = (total, total//2, 0, 0)[i % 4]
        args = (db, clerk, f"sale-{i}", f"C{buyer:02}", cart, f"{paid/100:.2f}", "Cash", details)
        bill = sales.checkout(*args)
        assert bill["total"] == total and bill["balance"] == total-paid
        if i % 10 == 0:
            assert sales.checkout(*args) == bill
        if i % 4 == 3:
            payment = (db, owner, bill["number"], str(total//100), "Card", f"settle-{i}")
            assert customers.settle(*payment) == customers.settle(*payment)
            paid = total
        purchases[buyer] += total
        payments[buyer] += paid

    for i, (spent, paid) in enumerate(zip(purchases, payments)):
        account = customers.account(db, owner, "live", f"C{i:02}")
        assert (account["total"], account["paid"], account["due"]) == (spent, paid, spent-paid)
    stock = inventory.catalogue(db, clerk)
    assert [p["stock"] for p in stock] == [0]*10 + [2]*10 + [14]*30
    assert [p["status"] for p in stock] == ["Critical"]*10 + ["Low"]*10 + ["Normal"]*30
    assert all("cost_pence" not in p for p in stock)
    with pytest.raises(ValueError):
        sales.checkout(db, clerk, "oversell", "C00",
                       [(products[20], 1, 100), (products[0], 1, 100)], "0", "Cash")
    assert inventory.catalogue(db, owner)[20]["stock"] == 14
    with pytest.raises(PermissionError):
        reports.summary(db, clerk, reports.Filters("Sales", "live"))
    with pytest.raises(PermissionError):
        admin.backup(db, clerk)
    assert sum(purchases) == 90000 and sum(payments) == 56250
    summary = reports.summary(db, owner, reports.Filters("Sales", "live"))
    assert summary.totals == {"Bills": 100, "Net units": 300, "Net sales": 900}
    ledger = reports.summary(db, owner, reports.Filters("Customer ledger", "live"))
    assert ledger.count == 100
    assert ledger.totals == {"Net purchases": 900, "Paid": 562.5, "Balance": 337.5}
    with db.connect() as conn:
        days = conn.exec_driver_sql("SELECT DISTINCT date(issued_at) FROM invoices").scalars().all()
    snapshots = [analytics.report(db, owner, "live", date.fromisoformat(day), "Today")["current"]
                 for day in sorted(days)]
    assert [sum(row[k] for row in snapshots) for k in ("orders", "units", "new", "revenue")] == [
        100, 300, 30, 90000]
    restored = tmp_path / "busy-shop.sqlite3"
    restored.write_bytes(admin.backup(db, owner))
    assert not any(inspect_database(restored, backup=True).values())
    with sqlite3.connect(restored.as_uri()+"?mode=ro", uri=True) as copy:
        assert copy.execute("SELECT count(*),sum(balance_pence) FROM receivables").fetchone() == (100, 33750)
    copy.close()


def test_page_timings(demo):
    """First authenticated page render and five same-session reruns on a tiny shop."""
    db, owner, clerk = demo
    pid = inventory.save(db, owner, dict(code="B01", name="Bag", category="Home", unit="piece",
                                        opening=10, reorder_level=2, lead_days=3, selling="10"))
    sales.checkout(db, clerk, "timing", "001", [(pid, 2, 1000)], "10", "Cash",
                   dict(name="Buyer", phone="0123456789", location="City"))
    train(db, "live", forecast.FOLDER)
    assert all(ok for ok, _ in forecast.refresh_predictions(db, owner, "live"))
    entry = str(Path(__file__).resolve().parents[1] / "app" / "main.py")
    try:
        for page in PAGES:
            app = AppTest.from_file(entry, default_timeout=45)
            app.session_state["token"] = owner
            app.session_state["page"] = page
            times = []
            for _ in range(6):
                started = perf_counter()
                app.run()
                times.append(perf_counter()-started)
                assert not app.exception and app.title[0].value == page
            print(f"TIMING {page} {times[0]:.3f} {median(times[1:]):.3f}", flush=True)
        app = AppTest.from_file(entry, default_timeout=45)
        app.session_state["token"] = clerk
        app.run()
        assert "Open churn risk" not in [b.label for b in app.button]
        app.selectbox[0].select("live").run()
        app.button(key="open_Forecast").click().run()
        assert app.selectbox[0].value == "live" and len(app.metric) == 1
        assert app.title[0].value == "Forecast" and not app.exception
    finally:
        from app.main import connect
        connect(database.DATABASE, len(database.MIGRATIONS)).dispose()
        connect.clear()
