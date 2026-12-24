"""Inventory service tests with isolated SQLite files and generated credentials."""

import secrets
from datetime import date, timedelta
from io import BytesIO

import pytest
from PIL import Image

from app.db.database import engine_for, migrate
from app.services import auth, toolbar
from app.services import inventory as inv

DETAILS = dict(name="Travel bag", category="Accessories", brand="Test", barcode="00042",
               unit="piece", selling="19.90", reorder_level=5, lead_days=3,
               shelf="A2", supplier="Example", expiry="2030-01-03", notes="Blue")
NEW = dict(DETAILS, code="bag-1", opening=6, cost="9.25")


@pytest.fixture
def shop(tmp_path):
    engine = engine_for(tmp_path / "shop.sqlite3")
    migrate(engine)
    password = secrets.token_urlsafe()
    auth.create_admin(engine, "owner", password)
    admin = auth.login(engine, "owner", password)
    auth.create_staff(engine, admin, "clerk", password)
    staff = auth.login(engine, "clerk", password)
    yield engine, admin, staff
    engine.dispose()


def test_photo_lifecycle_and_permissions(shop):
    db, admin, staff = shop
    stream = BytesIO()
    Image.new("RGBA", (800, 400)).save(stream, "PNG")
    with pytest.raises(ValueError):
        inv.save(db, admin, NEW, photo=b"not an image")
    assert not inv.catalogue(db, admin)
    pid = inv.save(db, admin, NEW, photo=stream.getvalue())
    assert inv.catalogue(db, staff, "test")[0]["has_photo"]
    with pytest.raises(PermissionError):
        inv.photos(db, "bad-token", [pid])
    inv.save(db, staff, DETAILS, pid)
    saved = inv.photos(db, staff, [pid])[pid]
    with Image.open(BytesIO(saved)) as image:
        assert image.format == "JPEG" and image.size == (512, 256)
    inv.save(db, admin, DETAILS, pid, remove_photo=True)
    assert not inv.photos(db, admin, [pid])


def test_expiry_alerts_and_stale_adjustment(shop):
    db, admin, staff = shop
    today = date.today()
    for offset, label in [(-1, "Expired"), (0, "Due soon"), (30, "Due soon"), (31, "")]:
        expiry = (today + timedelta(days=offset)).isoformat()
        pid = inv.save(db, admin, dict(NEW, code=f"P{offset}", expiry=expiry))
        row = next(r for r in inv.catalogue(db, staff) if r["id"] == pid)
        assert inv.expiry_status(row, today) == label
        assert not inv.expiry_status(dict(row, stock=0), today)
        assert not inv.expiry_status(dict(row, active=0), today)
    assert toolbar.summary(db, staff)["count"] == 3
    inv.adjust(db, admin, pid, 1, "Delivery", expected_stock=6)
    with pytest.raises(ValueError, match="Stock changed"):
        inv.adjust(db, staff, pid, 1, "Delivery", expected_stock=6)
    assert inv.ledger(db, admin, pid)[0]["balance"] == 7


def test_category_suggestions():
    assert inv.suggested_category("Fresh milk 1L", []) == "Dairy"
    assert inv.suggested_category("Eggs", []) == "Eggs"
    assert inv.suggested_category("Unrecognized", []) == ""
    saved = [dict(active=True, name="Milk", category="Local dairy")]
    assert inv.suggested_category("milk", saved) == "Local dairy"
    assert not inv.suggested_category("Milk", saved + [dict(saved[0], category="Other")])


def test_load_item_without_changing_stock(shop):
    from streamlit.testing.v1 import AppTest

    db, admin, staff = shop
    pid = inv.save(db, admin, NEW)
    inv.adjust(db, admin, pid, -2, "Sale correction")
    app = AppTest.from_string("""
import streamlit as st
from app.components.inventory import render
render(st.session_state.db, st.session_state.token, False)
""", default_timeout=30)
    app.session_state["db"] = db
    app.session_state["token"] = staff
    app.run()
    assert app.text_area[0].label == "Notes (optional)"
    app.text_input[0].set_value("bag-1").run()
    assert not app.exception and app.selectbox[0].value == "Travel bag"
    assert app.selectbox[1].value == "Accessories"
    assert not any("Cost price" in w.label for w in app.text_input)
    assert next(w for w in app.text_input if "Barcode" in w.label).value == "00042"
    assert not any("Opening stock" in w.label for w in app.number_input)
    app.text_input[0].set_value("").run()
    app.selectbox[0].select("Travel bag").run()
    assert not app.exception and app.text_input[0].value == "BAG-1"
    assert inv.catalogue(db, admin)[0]["stock"] == 4
    assert len(inv.ledger(db, admin, pid)) == 2


def test_shortcuts_filters_and_adjustment_preview(shop):
    from streamlit.testing.v1 import AppTest

    db, admin, staff = shop
    today = date.today()
    for code, stock, days in [("A", 1, 3), ("B", 8, -1), ("C", 0, -1), ("D", 6, 2)]:
        pid = inv.save(db, admin, dict(NEW, name=code, code=code, opening=stock,
                                       barcode="", expiry=str(today + timedelta(days=days))))
    inv.deactivate(db, admin, pid)
    app = AppTest.from_string("""
import streamlit as st
from app.components.inventory import render
render(st.session_state.db, st.session_state.token, False)
""", default_timeout=30)
    app.session_state["db"] = db
    app.session_state["token"] = staff
    app.run()
    app.selectbox(key="stock_query").select("C").run()
    for key, codes in [("Low", ["A"]), ("Critical", ["C"]), ("expiry", ["B", "A"]),
                       ("Active", ["A", "B", "C"])]:
        app.button(key="stock_show_" + key).click().run()
        assert not app.exception and app.dataframe[0].value["Code"].tolist() == codes
        assert "Cost (£)" not in app.dataframe[0].value.columns
    app.selectbox(key="stock_query").select("D").run()
    assert not app.dataframe
    app.button(key="stock_clear").click().run()
    assert len(app.dataframe[0].value) == 4
    next(b for b in app.button if b.label == "Adjust stock").click().run()
    assert next(b for b in app.button if b.label == "Apply adjustment").disabled
    next(w for w in app.number_input if w.label == "Quantity change").set_value(-2)
    next(w for w in app.selectbox if w.label == "Reason").select("Damaged goods")
    next(b for b in app.button if b.label == "Adjust stock").click().run()
    assert app.error and next(b for b in app.button if b.label == "Apply adjustment").disabled
    assert inv.catalogue(db, admin)[0]["stock"] == 1


def test_optional_notes(shop):
    db, admin, _ = shop
    pid = inv.save(db, admin, dict(NEW, notes=""))
    assert inv.catalogue(db, admin)[0]["notes"] is None
    inv.save(db, admin, DETAILS, pid)
    inv.save(db, admin, dict(DETAILS, notes=""), pid)
    assert inv.catalogue(db, admin)[0]["notes"] is None


def test_create_and_privacy(shop):
    db, admin, staff = shop
    pid = inv.save(db, admin, NEW)
    row, = inv.catalogue(db, admin, "00042", "Accessories", "Normal")
    assert row["code"] == "BAG-1" and row["cost_pence"] == 925 and row["selling_pence"] == 1990
    for key, value in DETAILS.items():
        if key != "selling":
            assert row[key] == value
    assert "cost_pence" not in inv.catalogue(db, staff)[0]
    with pytest.raises(PermissionError):
        inv.save(db, staff, NEW)
    with pytest.raises(PermissionError):
        inv.save(db, staff, dict(DETAILS, cost=None), pid)
    inv.save(db, staff, dict(DETAILS, name="Suitcase", category="Travel"), pid)
    assert inv.catalogue(db, admin, "suit", "Travel")[0]["cost_pence"] == 925
    assert not inv.catalogue(db, staff, category="Accessories")
    assert not inv.catalogue(db, staff, "%")
    with pytest.raises(PermissionError):
        inv.catalogue(db, "forged")
    auth.logout(db, staff)
    with pytest.raises(PermissionError):
        inv.adjust(db, staff, pid, 1, "Receipt")


def test_alert_boundaries_and_ledger(shop):
    db, admin, staff = shop
    pid = inv.save(db, admin, NEW)
    for change, expected, status in [(-1, 5, "Low"), (-4, 1, "Low"), (-1, 0, "Critical"),
                                     (8, 8, "Normal")]:
        assert inv.adjust(db, staff, pid, change, "Count correction") == expected
        assert inv.catalogue(db, staff, "bag-1", status=status)[0]["stock"] == expected
        ledger = inv.ledger(db, staff, pid)
        assert ledger[0]["balance"] == sum(r["delta"] for r in ledger) == expected
    assert ledger[-1]["reason"] == "Opening stock"
    assert ledger[0]["username"] == "clerk"
    for delta, reason in [(-9, "Oversold"), (1, "  "), (0, "Zero"), (1.5, "Partial")]:
        with pytest.raises(ValueError):
            inv.adjust(db, admin, pid, delta, reason)
    assert inv.ledger(db, admin, pid) == ledger
    with db.connect() as conn:
        assert conn.exec_driver_sql(
            "SELECT count(*) FROM audit_events WHERE action='stock_adjusted'"
        ).scalar_one() == 5


def test_invalid_fields_and_duplicate_codes(shop):
    db, admin, staff = shop
    for key, value in [("name", " "), ("unit", ""), ("code", ""), ("category", " "),
                       ("selling", "0"), ("selling", "1.001"), ("cost", "-1"),
                       ("cost", "NaN"), ("opening", -2), ("lead_days", -1),
                       ("expiry", "2025-02-29"), ("reorder_level", 2.5)]:
        with pytest.raises(ValueError):
            inv.save(db, admin, dict(NEW, **{key: value}))
    assert not inv.catalogue(db, admin)
    with pytest.raises(ValueError):
        inv.catalogue(db, staff, status="Unknown")
    with pytest.raises(ValueError):
        inv.catalogue(db, staff, query="x" * 121)
    pid = inv.save(db, staff, dict(DETAILS, code="001", opening=0))
    assert not inv.ledger(db, staff, pid)
    assert inv.catalogue(db, admin)[0]["cost_pence"] is None
    with pytest.raises(ValueError):
        inv.save(db, admin, dict(NEW, code=" 001 "))
    with pytest.raises(ValueError):
        inv.save(db, staff, dict(DETAILS, stock=20), pid)


def test_deactivation_and_history_isolation(shop):
    db, admin, staff = shop
    with db.begin() as conn:
        historic = conn.exec_driver_sql(
            "INSERT INTO products(source,code) VALUES ('retail_ii','BAG-1')"
        ).lastrowid
    assert not inv.catalogue(db, staff)
    with pytest.raises(ValueError):
        inv.adjust(db, admin, historic, 1, "Receipt")
    pid = inv.save(db, admin, NEW)
    inv.deactivate(db, staff, pid)
    assert inv.catalogue(db, admin, status="Inactive")[0]["stock"] == 6
    with pytest.raises(ValueError):
        inv.save(db, admin, dict(NEW, code=" BAG-1 "))
    with pytest.raises(ValueError):
        inv.adjust(db, staff, pid, -1, "Count")
    with pytest.raises(ValueError):
        inv.save(db, staff, DETAILS, pid)
    assert inv.ledger(db, admin, pid)[0]["balance"] == 6


def test_reconciliation_failure_rolls_back(shop):
    db, admin, _ = shop
    pid = inv.save(db, admin, NEW)
    with db.begin() as conn:
        conn.exec_driver_sql("UPDATE products SET stock=4 WHERE id=?", (pid,))
    with pytest.raises(ValueError, match="disagree"):
        inv.adjust(db, admin, pid, 1, "Receipt")
    with db.connect() as conn:
        assert conn.exec_driver_sql("SELECT stock FROM products").scalar_one() == 4
        assert conn.exec_driver_sql("SELECT count(*) FROM stock_movements").scalar_one() == 1
