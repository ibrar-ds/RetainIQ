"""Exercise the offline shell without the reference workbook or a live database."""

from importlib import import_module
import secrets

import pytest
from streamlit.testing.v1 import AppTest

from app import config
from app.db import database
from app.services import auth
from app.services.workspace import workbook_status

ENTRY = config.ROOT / "app" / "main.py"
PAGES = [
    "Dashboard", "Inventory", "Sales entry", "Revenue", "Churn risk",
    "Customers and bills", "Forecast", "Inventory insights", "Reports",
    "Users and settings", "Help Center",
]


@pytest.mark.parametrize("name", ["main", "db", "ml", "utils", "services", "components"])
def test_import(name):
    assert import_module(f"app.{name}")


def test_local_settings(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "ROOT", tmp_path)
    monkeypatch.delenv("RETAINIQ_WORKBOOK", raising=False)
    assert config.workbook_path() == tmp_path / "data/raw/online_retail_II.xlsx"
    (tmp_path / ".env").write_text("RETAINIQ_WORKBOOK=local.xlsx", encoding="utf-8")
    assert config.workbook_path() == tmp_path / "local.xlsx"
    target = tmp_path / "override.xlsx"
    monkeypatch.setenv("RETAINIQ_WORKBOOK", str(target))
    assert config.workbook_path() == target
    target.touch()
    assert "awaiting validation" in workbook_status(target)


def submit(app, username, password):
    app.text_input[0].set_value(username)
    app.text_input[1].set_value(password)
    for field in app.text_input:
        if field.label == "Confirm password":
            field.set_value(password)
    app.main.button[0].click().run()
    assert not app.exception


def test_field_suggestions():
    from app.components.suggestions import choices
    assert choices("category", ["dairy", None, "Tea", " tea "], "DAIRY")[:2] == ["DAIRY", "Tea"]
    assert choices("unit", ["Pack"]).count("Pack") == 1
    assert "Milk" in choices("name") and "Milk" not in choices("unit")
    assert choices("search", ["New item"]) == ["New item"]
    assert not set(choices("block")).intersection(choices("unblock"))


def test_navigation_without_data(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATABASE", tmp_path / "demo.db")
    monkeypatch.setenv("RETAINIQ_WORKBOOK", str(tmp_path / "missing.xlsx"))
    app = AppTest.from_file(str(ENTRY), default_timeout=30).run()
    assert not app.exception and not app.sidebar.button
    assert app.subheader[0].value == "Create first Admin"
    secret = secrets.token_urlsafe()
    submit(app, "owner", secret)
    assert app.subheader[0].value == "Sign in"
    submit(app, "owner", "wrong")
    assert app.error and not app.sidebar.button
    submit(app, "owner", secret)
    assert [button.label for button in app.sidebar.button] == PAGES + ["Sign out"]
    assert "No workbook found" in [item.value for item in app.sidebar.caption]
    assert app.title[0].value == "Dashboard"
    assert [metric.value for metric in app.metric] == ["£0.00", "0", "—", "0", "0"]
    assert "No matching sales" in app.info[0].value
    other = secrets.token_urlsafe()
    for page in PAGES[1:]:
        app.button(key=f"nav_{page}").click().run()
        assert not app.exception
        assert app.title[0].value == page
        if page == "Inventory":
            assert "No live products" in app.info[0].value
            assert any("Cost price" in widget.label for widget in app.text_input)
            for label, value in [("Item code *", "A1"), ("Item name *", "Bag"),
                                 ("Category *", "Travel"), ("Selling price (£) *", "12.99")]:
                next(w for w in [*app.text_input, *app.selectbox] if w.label == label).set_value(value)
            next(b for b in app.main.button if b.label == "Save item").click().run()
            assert not app.exception and app.success
            assert app.dataframe[0].value.iloc[0]["Status"] == "Critical"
            next(b for b in app.main.button if b.label == "Adjust stock").click().run()
            next(w for w in app.number_input if w.label == "Quantity change").set_value(7)
            next(w for w in app.selectbox if w.label == "Reason").select("Stock received")
            # AppTest reruns the full page, so reopen the dialog to render its updated preview.
            next(b for b in app.button if b.label == "Adjust stock").click().run()
            assert not next(b for b in app.button if b.label == "Apply adjustment").disabled
            next(b for b in app.button if b.label == "Apply adjustment").click().run()
            assert not app.exception and app.dataframe[0].value.iloc[0]["Stock"] == 7
        elif page == "Sales entry":
            app.radio[1].set_value("New customer").run()
            for label, value in [("Customer code *", "C01"), ("Full name *", "Test Customer"),
                                 ("Phone *", "0123456789"), ("Location *", "Islamabad"),
                                 ("Amount paid (£)", "10")]:
                next(w for w in [*app.text_input, *app.selectbox] if w.label == label).set_value(value)
            app.multiselect[0].set_value(["A1"]).run()
            assert not app.exception
            next(b for b in app.main.button if b.label == "Save bill").click().run()
            assert not app.exception and app.success
            assert app.metric[-1].value == "£2.99"
            app.main.button[0].click().run()
            app.radio[0].set_value("Historical CSV").run()
            assert app.get("file_uploader") and not app.exception
        elif page == "Revenue":
            app.selectbox[0].select("live").run()
            assert not app.exception and app.metric[0].value == "£12.99"
            assert app.metric[-2].value == "£10.00"
            assert app.metric[-1].value == "£2.99"
        elif page == "Reports":
            assert "No matching records" in app.info[0].value
            app.selectbox[1].select("live").run()
            assert not app.exception and len(app.get("download_button")) == 2
        elif page == "Inventory insights":
            assert app.metric[0].label == "All products"
            assert app.dataframe[0].value.iloc[0]["Code"] == "A1"
            assert "ABC" in app.dataframe[0].value.columns
        elif page == "Forecast":
            assert "No saved forecast" in app.info[0].value
            assert any(b.label == "Refresh Predictions" for b in app.main.button)
        elif page == "Churn risk":
            assert "No scores saved" in app.info[0].value
            assert any(b.label == "Refresh scores" for b in app.main.button)
        elif page == "Customers and bills":
            app.radio[0].set_value("Customer ledger").run()
            assert not app.exception and app.metric[-1].value == "£2.99"
            next(b for b in app.main.button if b.label == "Record payment").click().run()
            assert not app.exception and app.success
            assert app.metric[-1].value == "£0.00"
            app.radio[0].set_value("All bills").run()
            assert not app.exception and app.dataframe[0].value.iloc[0]["Status"] == "Paid"
            app.radio[0].set_value("Customer ledger").run()
            next(w for w in app.selectbox if w.label == "Reason").select("Account review")
            next(b for b in app.main.button if b.label == "Block customer").click().run()
            assert not app.exception and app.info and not app.metric
            app.radio[0].set_value("Blocked").run()
            next(w for w in app.selectbox if w.label == "Reason").select("Review completed")
            next(b for b in app.main.button if b.label == "Unblock customer").click().run()
            assert not app.exception and app.info and app.success
        elif page == "Users and settings":
            submit(app, "cashier", other)
            assert app.success
        elif page == "Help Center":
            assert [tab.label for tab in app.tabs] == ["Quick guide", "FAQ", "About us", "Contact"]
    next(b for b in app.main.button if b.label == "Back to dashboard").click().run()
    assert app.title[0].value == "Dashboard"
    staff = AppTest.from_file(str(ENTRY), default_timeout=30).run()
    submit(staff, "cashier", other)
    assert {b.label for b in staff.sidebar.button} == auth.SHARED | {"Sign out"}
    assert [m.label for m in staff.metric] == ["Net units"]
    assert [c.value for c in staff.sidebar.caption] == ["Retention and revenue intelligence"]
    app.run()
    assert app.metric[0].label == "Net sales"
    staff.button(key="nav_Inventory").click().run()
    assert not staff.exception
    assert not any("Cost price" in widget.label for widget in staff.text_input)
    assert "Cost (£)" not in staff.dataframe[0].value.columns
    staff.session_state["page"] = "Revenue"
    staff.run()
    assert not staff.exception and not staff.metric and not staff.sidebar.button
    assert staff.subheader[0].value == "Sign in"
    current = app.title[0].value
    app.button(key="logout").click().run()
    assert app.button(key="confirm_logout") and app.sidebar.button
    app.button(key="cancel_logout").click().run()
    assert not app.exception and app.title[0].value == current
    app.button(key="logout").click().run()
    app.button(key="confirm_logout").click().run()
    assert not app.exception and not app.sidebar.button
    assert app.subheader[0].value == "Sign in"
    assert not (tmp_path / "missing.xlsx").exists()
