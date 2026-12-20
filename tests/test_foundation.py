"""Exercise the offline shell without the reference workbook or a live database."""

from importlib import import_module

import pytest
from streamlit.testing.v1 import AppTest

from app import config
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


def test_navigation_without_data(tmp_path, monkeypatch):
    monkeypatch.setenv("RETAINIQ_WORKBOOK", str(tmp_path / "missing.xlsx"))
    app = AppTest.from_file(str(ENTRY), default_timeout=30).run()
    assert not app.exception
    assert [button.label for button in app.sidebar.button] == PAGES
    assert "No workbook found" in [item.value for item in app.sidebar.caption]
    assert app.title[0].value == "Dashboard"
    assert [metric.value for metric in app.metric] == ["—"] * 4
    assert "No sales imported" in app.info[0].value
    for page in PAGES[1:]:
        app.button(key=f"nav_{page}").click().run()
        assert not app.exception
        assert app.title[0].value == page
        assert "Preview only" in app.info[0].value
    app.main.button[0].click().run()
    assert app.title[0].value == "Dashboard"
    assert not app.exception
    assert not list(tmp_path.iterdir())
