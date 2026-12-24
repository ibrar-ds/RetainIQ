"""Hand calculations and isolated inventory views for Admin and Staff."""

from datetime import date, timedelta
import secrets

import pytest
from sqlalchemy import event
from streamlit.testing.v1 import AppTest

from app.db.database import engine_for, migrate
from app.services import auth, insights
from app.components.insights import _leaders


def test_reorder_ranking():
    rows = [dict(code=str(i), suggested=n) for i, n in
            enumerate([None, 0, 2, 9, 7, 6, 1, 2])]
    assert [r["code"] for r in _leaders(rows[::-1], "suggested")] == ["3", "4", "5", "2", "7"]
    assert not _leaders(rows[:2], "suggested")


def test_stock_math():
    r = insights.plan(25, 4, 10, 2)
    assert r["lead_units"] == 40 and r["safety"] == pytest.approx(6.6)
    assert r["point"] == pytest.approx(46.6) and r["suggested"] == 22
    assert r["cover"] == 2.5 and r["risk"] == "High"
    exact = insights.plan(40, 4, 10, 0)
    assert exact["suggested"] == 0 and exact["risk"] == "Watch"
    assert insights.plan(5, None, 2, 1)["suggested"] is None
    assert insights.plan(5, None, 2, 1)["cover"] == 2.5
    assert insights.plan(None, 7, 4, 1)["risk"] == "Unknown"
    assert insights.plan(0, 7, 4, 1)["risk"] == "Out of stock"
    assert insights.plan(5, 7, 0, 0)["cover"] is None
    assert insights.plan(5, 7, 0, 0)["risk"] == "No demand"
    assert not insights.dead_stock(5, 89, 90)
    assert insights.dead_stock(5, 90, 90)
    assert not insights.dead_stock(0, 100, 90)
    assert insights.dead_stock(None, 100, 90) is None


@pytest.fixture
def shop(tmp_path):
    engine = engine_for(tmp_path / "stock.sqlite3")
    migrate(engine)
    secret = secrets.token_urlsafe()
    auth.create_admin(engine, "Owner", secret)
    admin = auth.login(engine, "Owner", secret)
    auth.create_staff(engine, admin, "Clerk", secret)
    staff = auth.login(engine, "Clerk", secret)
    today = date.today()
    with engine.begin() as conn:
        run = conn.exec_driver_sql
        run("INSERT INTO invoices(source,number,issued_at) VALUES ('live','1',?)", (str(today),))
        for pid, age in enumerate([120, 90, 89, 0, 120, 120], 1):
            run("INSERT INTO products(source,code,stock,lead_days) VALUES ('live',?,5,4)",
                (str(pid),))
            run("""INSERT INTO stock_movements(product_id,delta,reason,recorded_at)
                   VALUES (?,5,'Opening',?)""", (pid, str(today-timedelta(days=age))))
        for pid, qty in [(1, 80), (5, 15), (6, 5)]:
            run("""INSERT INTO items(source,invoice_id,product_id,sold_at,quantity,
                   unit_millipounds,amount_pence) VALUES ('live',1,?,?,?,1000,?)""",
                (pid, str(today), qty, qty*100))
        run("INSERT INTO products(source,code) VALUES ('retail_ii','12345')")
        run("""INSERT INTO invoices(source,number,issued_at)
               VALUES ('retail_ii','2','2011-12-01')""")
        run("""INSERT INTO items(source,invoice_id,product_id,sheet,source_row,sold_at,
               quantity,unit_millipounds,amount_pence)
               VALUES ('retail_ii',2,7,1,2,'2011-12-01',90,1000,9000)""")
    yield engine, admin, staff
    engine.dispose()


def test_sale_dates_ignore_returns_and_future_sales(shop):
    engine, *_ = shop
    with engine.begin() as conn:
        for row, stamp, qty in [(3, "2011-11-30", -1), (4, "2011-12-02", -1),
                                (5, "2011-12-04", 2)]:
            conn.exec_driver_sql("""
                INSERT INTO items(source,invoice_id,product_id,sheet,source_row,sold_at,
                                  quantity,unit_millipounds,amount_pence)
                VALUES ('retail_ii',2,7,1,?,?,?,1000,?)
            """, (row, stamp, qty, qty*100))
        item, = insights._history(conn, "retail_ii", date(2011, 12, 3), True)
        assert item["first"] == item["last"] == date(2011, 12, 1)
        assert sum(item["days"]) == 90 and item["net_pence"] == 8800


def test_age_forecast_and_abc(shop, monkeypatch):
    engine, admin, _ = shop
    snapshot = dict(series=[dict(target="Products", code="1", estimates=[10]*30)])
    monkeypatch.setattr(insights.forecast, "snapshot", lambda *args: snapshot)
    rows = insights.report(engine, admin, "live")["rows"]
    assert [rows[i]["abc"] for i in (0, 4, 5)] == ["A", "B", "C"]
    assert rows[0]["demand"] == 10 and rows[0]["fast"]
    assert rows[1]["dead"] and not rows[2]["dead"]
    assert rows[3]["basis"] == "New" and rows[3]["suggested"] is None
    snapshot["stale"] = True
    updated = insights.report(engine, admin, "live", 89)["rows"]
    assert updated[2]["dead"] and updated[0]["demand"] == pytest.approx(80/30)
    real, = insights.report(engine, admin, "retail_ii")["rows"]
    demo, = insights.report(engine, admin, "retail_ii", simulate=True)["rows"]
    assert real["stock"] is None and real["suggested"] is None
    assert demo["stock"] == 14 and demo["lead"] == 7 and demo["dead"] is None
    with pytest.raises(ValueError):
        insights.report(engine, admin, "live", simulate=True)


def test_staff_projection(shop):
    engine, _, staff = shop
    queries = []
    event.listen(engine, "before_cursor_execute",
                 lambda conn, cursor, sql, *args: queries.append(sql.lower()))
    rows = insights.report(engine, staff, "live")["rows"]
    assert all("abc" not in r and "net_pence" not in r for r in rows)
    assert not any("amount_pence" in sql or "selling_pence" in sql for sql in queries)
    app = AppTest.from_string("""
import streamlit as st
from app.components.insights import render
render(st.session_state.engine, st.session_state.token)
""", default_timeout=30)
    app.session_state["engine"] = engine
    app.session_state["token"] = staff
    app.run()
    assert not app.exception
    assert "ABC" not in app.dataframe[0].value.columns
    assert not any("sales" in col.lower() for col in app.dataframe[0].value.columns)
    assert "Class A" not in app.selectbox[1].options
    assert app.metric[-1].label == "Out of stock" and app.metric[-1].value == "0"
    app.radio[0].set_value("Units sold").run()
    assert not app.exception and app.radio[0].value == "Units sold"
    app.selectbox[1].select("Dead stock").run()
    assert not app.radio and app.dataframe[0].value["Code"].tolist() == ["2"]
    app.selectbox[0].select("retail_ii").run()
    assert app.metric[-1].value == "Unknown"
    assert app.radio[0].options == ["Units sold"]
    app.toggle[0].set_value(True).run()
    assert not app.exception and app.dataframe[0].value.iloc[0]["Demo stock"] == 14
    assert app.metric[-1].value == "0" and app.metric[3].value == "Unknown"
