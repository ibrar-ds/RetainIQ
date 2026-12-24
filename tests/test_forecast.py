"""Forecast calendar, leakage, access and failed-publication regressions."""

from datetime import date, timedelta
import json
import secrets

import numpy as np
import pytest
from streamlit.testing.v1 import AppTest

from app.db.database import engine_for, migrate
from app.components.forecast import _comparison
from app.ml import forecasting as f
from app.services import auth, forecast

DAY = timedelta(days=1)
START = date(2020, 1, 1)


def test_comparison_uses_complete_periods():
    item = dict(target="Units", history=[500] + [2]*30, estimates=[3]*30)
    assert "60.0 units" in _comparison(item) and "+50.0%" in _comparison(item)
    item.update(target="Revenue", history=[0]*30)
    assert "£0.00" in _comparison(item) and "%" not in _comparison(item)
    item.update(history=[-1]*30)
    assert "%" not in _comparison(item)
    item.update(history=[1]*29)
    assert "No 30-day comparison" in _comparison(item)


def test_streamed_history_matches_daily_totals(tmp_path):
    engine = engine_for(tmp_path / "history.sqlite3")
    migrate(engine)
    with engine.begin() as conn:
        db = conn.connection.driver_connection
        for source in ("live", "retail_ii"):
            db.execute("INSERT INTO products(source,code) VALUES (?, 'A')", (source,))
            db.execute("INSERT INTO invoices(source,number,issued_at) VALUES (?, '1', ?)",
                       (source, str(START)))
        db.execute("INSERT INTO products(source,code) VALUES ('retail_ii','B')")
        db.execute("""INSERT INTO items(source,invoice_id,product_id,sold_at,quantity,
                      unit_millipounds,amount_pence) VALUES ('live',1,1,?,8,1000,800)""",
                   (str(START),))
        rows = [(2, 2, 4), (2, 0, 3), (2, 0, -1), (3, 2, -2), (2, 0, 1), (2, 4, 99)]
        for i, (pid, offset, qty) in enumerate(rows, 2):
            db.execute("""INSERT INTO items(source,invoice_id,product_id,sold_at,quantity,
                          unit_millipounds,amount_pence,sheet,source_row)
                          VALUES ('retail_ii',2,?,?,?,1000,?,1,?)""",
                       (pid, f"{START+offset*DAY} 23:59:59", qty, qty*100, i))
        cutoff = START+3*DAY
        expected = f.daily([(START, "A", 300, 4), (START+2*DAY, "A", 400, 4),
                            (START+2*DAY, "B", -200, 0)], cutoff)
        actual = f.load_daily(db, "retail_ii", cutoff)
        assert actual[0] == START and set(actual[3]) == {"A", "B"}
        for i in (1, 2):
            np.testing.assert_array_equal(actual[i], expected[i])
        for code in expected[3]:
            np.testing.assert_array_equal(actual[3][code], expected[3][code])
        assert f.load_daily(db, "live", START)[2].tolist() == [8]
        assert f.load_daily(db, "retail_ii")[2].tolist() == [4, 0, 4, 0, 99]
        with pytest.raises(ValueError, match="No sales"):
            f.load_daily(db, "retail_ii", START-DAY)
    engine.dispose()


def test_calendar_and_zeros():
    report = f.build([(START, "A", 0, 0), (START+2*DAY, "A", 250, 2)], START+2*DAY)
    assert report["outputs"][0]["history"] == [0, 0, 2.5]
    assert report["dates"] == [str(START+i*DAY) for i in range(3, 33)]
    assert report["outputs"][1]["estimates"] == [2]*30
    assert not report["folds"]
    assert f.metrics([0, 0], [0, 0]) == dict(MAE=0, RMSE=0, sMAPE=0)
    assert f.metrics([0, 0], [0, 1])["sMAPE"] == 100
    for method in f.METHODS:
        assert not f.predict(np.zeros(90), START, method).any()
    with pytest.raises(ValueError):
        f.build([], START)


def test_rolling_and_future_isolation():
    rows = [(START+i*DAY, "A", 100*(1+i%7), 1+i%7) for i in range(91)]
    cutoff = START+90*DAY
    added = [(cutoff+DAY, "future", 999999, 999)]
    a, b = f.build(rows, cutoff), f.build(rows+added, cutoff)
    assert a == b
    assert len(a["folds"]) == 12
    assert a["winners"]["Products"] == "Weekly naive"
    data = f.daily(rows+[(START+60*DAY, "later", 500, 999)], cutoff)
    assert [code for _, code, _ in f.series(data, 60)] == [None, None, "A"]
    y = data[2]
    before = f.predict(y[:60], START, "XGBoost")
    y[60:] = 100000
    np.testing.assert_array_equal(before, f.predict(y[:60], START, "XGBoost"))


def test_refresh(tmp_path, monkeypatch):
    engine = engine_for(tmp_path / "shop.sqlite3")
    migrate(engine)
    password = secrets.token_urlsafe()
    auth.create_admin(engine, "Owner", password)
    admin = auth.login(engine, "Owner", password)
    auth.create_staff(engine, admin, "Clerk", password)
    staff = auth.login(engine, "Clerk", password)
    monkeypatch.setattr(forecast, "FOLDER", tmp_path)
    with engine.begin() as conn:
        conn.exec_driver_sql("INSERT INTO products(source,code,name) VALUES ('live','A','Bag')")
    folder = tmp_path / "live" / "v1"
    folder.mkdir(parents=True)
    today = date.today()
    report = f.build([(today, "A", 12345, 3)], today)
    report.update(latest=None, source="live", version="v1")
    path = folder / "report.json"
    path.write_text(json.dumps(report))
    for fn in (forecast.refresh, forecast.refresh_predictions):
        with pytest.raises(PermissionError):
            fn(engine, staff, "live")
    def fail(*args):
        raise ValueError("No model")
    monkeypatch.setattr(forecast.churn, "refresh", fail)
    assert [ok for ok, _ in forecast.refresh_predictions(engine, admin, "live")] == [True, False]
    assert forecast.refresh(engine, admin, "live") == "v1"
    user_view = forecast.snapshot(engine, staff, "live")
    assert "Revenue" not in str(user_view) and "123.45" not in str(user_view)
    assert len(user_view["dates"]) == 30
    assert user_view["version"] is None and all("method" not in s for s in user_view["series"])
    assert user_view["series"][1]["estimates"] == [3]*30
    saved = forecast.snapshot(engine, admin, "live")
    assert saved["series"][0]["estimates"] == [123.45]*30
    path.write_text("{}")
    with pytest.raises(ValueError):
        forecast.refresh(engine, admin, "live")
    after = forecast.snapshot(engine, admin, "live")
    assert after["stale"] and after["series"] == saved["series"]
    for token in (staff, admin):
        app = AppTest.from_string("""
import streamlit as st
from app.components.forecast import render
render(st.session_state.engine, st.session_state.token)
""", default_timeout=30)
        app.session_state["engine"] = engine
        app.session_state["token"] = token
        app.run()
        app.selectbox[0].select("live").run()
        assert not app.exception and len(app.get("plotly_chart")) == 1
        assert bool(app.button) == (token == admin)
        assert len(app.metric) == (2 if token == admin else 1)
        assert ("Revenue" in app.selectbox[1].options) == (token == admin)
        app.selectbox[1].select("A · Bag").run()
        app.radio[0].set_value("Bar").run()
        assert not app.exception and len(app.get("plotly_chart")) == 1
        assert any("Same estimate every day" in c.value for c in app.caption)
        assert app.dataframe[-1].value.iloc[0]["Direction"] == "Short history"
        if token == staff:
            assert all("£" not in c.value for c in app.caption)
    engine.dispose()
