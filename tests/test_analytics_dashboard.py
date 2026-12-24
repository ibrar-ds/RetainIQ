"""Calendar, accounting and access checks using isolated SQLite records."""

from datetime import date
import secrets

import pytest

from app.demo import generate
from app.components.analytics import CHARTS, best_sellers, change_bars, chart
from app.db.database import engine_for, migrate
from app.services import analytics as stats
from app.services import auth, customers, history_csv, inventory, sales


@pytest.fixture
def shop(tmp_path):
    db = engine_for(tmp_path / "analytics.sqlite3")
    migrate(db)
    secret = secrets.token_urlsafe()
    auth.create_admin(db, "Owner", secret)
    admin = auth.login(db, "Owner", secret)
    auth.create_staff(db, admin, "Clerk", secret)
    staff = auth.login(db, "Clerk", secret)
    fields = dict(unit="piece", opening=3, reorder_level=2, lead_days=1)
    a = inventory.save(db, admin, dict(fields, code="A", name="Cup", category="Home", selling="10"))
    b = inventory.save(db, admin, dict(fields, code="B", name="Pen", category="Office", selling="20"))
    yield db, admin, staff, a, b
    db.dispose()


def _sale(shop):
    db, _, staff, a, b = shop
    bill = sales.checkout(db, staff, "sale", "001", [(a, 2, 1000), (b, 3, 2000)],
                          "25", "Cash", dict(name="Buyer", phone="012345678", location="City"))
    with db.begin() as c:
        c.exec_driver_sql("UPDATE invoices SET issued_at='2023-12-31 23:59:59'")
        c.exec_driver_sql("UPDATE payments SET paid_at='2023-12-31 23:59:59'")
    return bill["number"]


def test_dashboard_latest_activity_and_peaks(shop):
    from app.components.analytics import _peak
    db, admin, staff, *_ = shop
    _sale(shop)
    day = date(2024, 1, 10)
    sale = date(2023, 12, 31)
    for category in ("Home", "Office", None):
        result = stats.report(db, staff, "live", day, "Today", category, latest_through=day)
        assert result["latest"] == sale
    assert stats.report(db, admin, "live", day, "Today", latest_through=date(2023, 1, 1))["latest"] is None
    now = stats.report(db, admin, "live", sale, "Today")["current"]
    assert _peak(now, "revenue", "Today") == ("23:00–23:59", "£80.00")
    now = stats.report(db, staff, "live", sale, "Month")["current"]
    assert _peak(now, "units", "Month") == ("Sun, 31 Dec", "5")
    now["series"][0]["units"] = 5
    assert _peak(now, "units", "Month")[0].endswith("+ 1 more")
    assert _peak(result["current"], "units", "Today") is None


def test_no_previous_query_when_comparison_disabled(shop, monkeypatch):
    db, admin, staff, *_ = shop
    _sale(shop)
    original = stats._snapshot
    calls = []

    def track(*args):
        calls.append(args[3])
        return original(*args)

    monkeypatch.setattr(stats, "_snapshot", track)
    day = date(2023, 12, 31)
    for token, page in [(admin, "Revenue"), (admin, "Dashboard"), (staff, "Dashboard")]:
        calls.clear()
        data = stats.report(db, token, "live", day, "Month", page=page, compare=False)
        assert data["previous"] is None and len(calls) == 1
        assert chart(data, "units", "Pie", compare=False).data
        both = stats.report(db, token, "live", day, "Month", page=page)
        assert len(calls) == 3 and both["current"] == data["current"]


def test_progress_and_targets(shop):
    from app.components import visuals
    db, admin, staff, *_ = shop
    day = date(2023, 12, 31)
    goals = dict(revenue=4000, orders=0, units=10)
    with pytest.raises(PermissionError):
        stats.save_targets(db, staff, "live", day, "Month", **goals)
    with pytest.raises(ValueError):
        stats.save_targets(db, admin, "live", day, "Month", revenue=-1, orders=0, units=0)
    stats.save_targets(db, admin, "live", day, "Month", **goals)
    assert stats.report(db, admin, "live", day.replace(day=1), "Month")["targets"] == goals
    for user, source, period, category in [(staff, "live", "Month", None),
            (admin, "csv", "Month", None), (admin, "live", "Year", None),
            (admin, "live", "Month", "Home")]:
        assert not stats.report(db, user, source, day, period, category)["targets"]
    assert visuals.percent(8, 0) is None
    assert visuals.percent(8, 4) == 200
    rows = [dict(stock=None, suggested=None), dict(stock=0, suggested=2)]
    assert [item[1:3] for item in visuals.availability(rows)] == [(0, 1), (1, 1), (1, 1)]


def test_live_refresh_and_categories(shop):
    db, admin, _, a, _ = shop
    day = date(2023, 12, 31)

    def report(**kw):
        return stats.report(db, admin, "live", day, "Today", **kw)

    assert not report()["current"]["has_data"]
    number = _sale(shop)
    data = report()
    now = data["current"]
    assert (now["orders"], now["new"], now["units"], now["average"]) == (1, 1, 5, 8000)
    assert (now["revenue"], now["receipts"], now["open"]) == (8000, 2500, 5500)
    assert now["series"][23]["revenue"] == 8000
    assert data["stock"] == {"active": 2, "low": 1, "critical": 1}
    assert stats.categories(db, admin, "live") == ["Home", "Office"]
    home = report(category="Home")["current"]
    assert (home["revenue"], home["orders"], home["units"]) == (2000, 1, 2)
    assert home["open"] is None and home["receipts"] is None
    assert report(category="Office")["current"]["revenue"] + home["revenue"] == now["revenue"]
    inventory.adjust(db, admin, a, 3, "Restock")
    assert report()["stock"]["low"] == 0
    customers.settle(db, admin, number, "15", "Cash", "payment")
    with db.begin() as c:
        c.exec_driver_sql("UPDATE payments SET paid_at='2024-01-01' WHERE request_id='payment'")
    assert report()["current"]["open"] == 5500
    jan = stats.report(db, admin, "live", date(2024, 1, 1), "Today", page="Revenue")
    assert jan["previous"]["revenue"] == 8000
    assert jan["current"]["revenue"] == 0
    assert jan["current"]["receipts"] == 1500
    assert jan["current"]["open"] == 4000


def test_staff_payload_and_charts(shop):
    db, admin, staff, *_ = shop
    _sale(shop)
    day = date(2023, 12, 31)
    with pytest.raises(PermissionError):
        stats.report(db, staff, "live", day, "Month", page="Revenue")
    with pytest.raises(PermissionError):
        stats.report(db, "bad", "live", day, "Month")
    data = stats.report(db, staff, "live", day, "Month")
    assert data["leaders"][0]["units"] == 3
    assert set(data["current"]) == {"units", "labels", "series", "has_data", "interval"}
    assert all(set(p) == {"units"} for p in data["current"]["series"])
    with pytest.raises(PermissionError):
        chart(data, "revenue", "Bar")
    for mode in CHARTS:
        figure = chart(data, "units", mode)
        assert len(figure.data) == (1 if mode == "Pie" else 2)
        for trace in figure.data:
            amounts = trace.values if mode == "Pie" else trace.y
            assert trace.customdata is None and sum(amounts) in (5, 0)
            assert "£" not in trace.hovertemplate and "sales" not in trace.hovertemplate
    assert stats.report(db, admin, "live", day, "Month")["current"]["revenue"] == 8000


def test_pie_shares_and_refunds():
    assert CHARTS == ["Pie", "Bar", "Line"]
    day = date(2024, 5, 6)
    def snapshot(values):
        return dict(interval=(day, day), series=[{"revenue": n} for n in values])
    data = dict(admin=True, current=snapshot([120, 300, 0, 0, 0, 0, 0, 80]),
                previous=snapshot([100, 0, 200]))
    pies = chart(data, "revenue", "Pie").data
    assert len(pies) == 2 and pies[0].type == "pie"
    assert list(pies[0].labels) == ["Mon", "Tue"]
    assert list(pies[0].values) == [2, 3]
    assert pies[0].marker.colors[0] == pies[1].marker.colors[0]
    assert len(chart(data, "revenue", "Pie", compare=False).data) == 1
    for period, count, groups in (("Year", 12, 4), ("Today", 24, 6), ("Today", 1, 1)):
        data["current"] = snapshot([100] * count)
        trace = chart(data, "revenue", "Pie", False, period=period).data[0]
        assert len(trace.labels) == groups and sum(trace.values) == count
    data["current"] = snapshot([0])
    assert not chart(data, "revenue", "Pie", False).data
    data["current"] = snapshot([-50, 200])
    with pytest.raises(ValueError, match="negative"):
        chart(data, "revenue", "Pie")
    with pytest.raises(ValueError, match="Average"):
        chart(data, "average", "Pie")
    data["admin"] = False
    with pytest.raises(PermissionError):
        chart(data, "revenue", "Pie")


def test_chart_totals_and_role_boundaries():
    day = date(2024, 5, 10)
    data = dict(admin=True)
    for name, amounts in (("current", [800, -200, 100]), ("previous", [500, 100])):
        data[name] = dict(interval=(day, day), labels=list("ABC")[:len(amounts)],
                          series=[dict(revenue=n, average=None, units=n // 100) for n in amounts])
    assert list(chart(data, "revenue", "Running total", cumulative=True).data[0].y) == [8, 6, 7]
    assert list(change_bars(data, "revenue").data[0].y) == [3, -3]
    assert list(change_bars(data, "average").data[0].y) == [None, None]
    with pytest.raises(ValueError):
        chart(data, "average", "Running total", cumulative=True)
    data["admin"] = False
    with pytest.raises(PermissionError):
        change_bars(data, "revenue")
    assert list(change_bars(data, "units").data[0].y) == [3, -3]
    fig = best_sellers([dict(code="01", units=8), dict(code="B", name="Book", units=2)])
    assert list(fig.data[0].x) == [8, 2]
    assert list(fig.layout.yaxis.ticktext) == ["01", "B"]


def test_refunds_and_first_purchase(shop):
    db, token, *_ = shop
    with db.begin() as c:
        run = c.exec_driver_sql
        cid = run("INSERT INTO customers(source,code) VALUES ('retail_ii','009')").lastrowid
        pid = run("INSERT INTO products(source,code,name) VALUES ('retail_ii','019','BLUE BAG')").lastrowid
        for line, month, qty, customer in [(2, 1, -1, cid), (3, 2, 3, cid), (4, 2, -1, cid),
                                           (5, 2, 2, None), (6, 3, 1, cid)]:
            day = f"2011-{month:02d}-01"
            bill = run("""INSERT INTO invoices(source,number,customer_id,issued_at)
                          VALUES ('retail_ii',?,?,?)""", (str(line), customer, day)).lastrowid
            run("""INSERT INTO items(source,invoice_id,product_id,sheet,source_row,sold_at,
                   quantity,unit_millipounds,amount_pence)
                   VALUES ('retail_ii',?,?,1,?,?,?,?,?)""", (bill, pid, line, day, qty, 1000, qty*100))
    data = stats.report(db, token, "retail_ii", date(2011, 2, 28), "Month", "Bags")
    now = data["current"]
    assert (now["revenue"], now["units"], now["orders"], now["average"], now["new"]) == (400, 4, 2, 200, 1)
    assert now["receipts"] is None and now["open"] is None
    assert data["previous"]["revenue"] == -100 and data["previous"]["average"] is None
    from app.services import geography
    with db.begin() as conn:
        conn.exec_driver_sql("UPDATE invoices SET country='EIRE' WHERE source='retail_ii'")
    rows, _, _ = geography.summary(db, token, now["interval"], "Bags")
    assert rows == [dict(country="Ireland", revenue=400, orders=2, customers=1,
                         risk=None, scored=0)]
    with pytest.raises(PermissionError):
        geography.summary(db, shop[2], now["interval"])
    assert stats.report(db, token, "retail_ii", date(2011, 3, 1), "Month")["current"]["new"] == 0


def test_demo_upload(shop, tmp_path):
    db, admin, *_ = shop
    file = tmp_path / "data/demo_sales.csv"
    generate(file)
    generate(file)
    data = file.read_bytes()
    preview = history_csv.process(db, admin, data)
    assert (preview["new"], preview["lines"]) == (2, 3)
    assert history_csv.process(db, admin, data, commit=True)["new"] == 2
    assert history_csv.process(db, admin, data, commit=True)["new"] == 0
    report = stats.report(db, admin, "csv", date(2024, 5, 10), "Today", page="Revenue")
    totals = report["current"]
    assert (totals["revenue"], totals["orders"], totals["new"]) == (2300, 2, 2)
    file.write_bytes(b"existing")
    with pytest.raises(FileExistsError):
        generate(file)
    assert file.read_bytes() == b"existing"


def test_periods_and_csv(shop):
    db, admin, *_ = shop
    day = date(2024, 1, 1)
    assert stats.windows(day, "Week")[1] == (date(2023, 12, 25),)*2
    assert stats.windows(day, "Month")[1] == (date(2023, 12, 1),)*2
    assert stats.windows(date(2024, 2, 29), "Year")[1] == (date(2023, 1, 1), date(2023, 2, 28))
    assert stats.windows(date(2024, 2, 29), "Month")[1][-1] == date(2024, 1, 31)
    assert stats.percent(12000, 10000) == 20 and stats.percent(12000, 0) is None
    csv = history_csv.TEMPLATE + "1,2023-01-01,C,,,,A,1,100,0\n" + (
        "2,2024-01-01,C,,,,A,2,50,20\n2,2024-01-01,C,,,,B,1,20,20\n")
    assert history_csv.process(db, admin, csv.encode(), commit=True)["new"] == 2
    data = stats.report(db, admin, "csv", day, "Year", page="Revenue")
    assert data["current"]["orders"] == 1 and data["current"]["new"] == 0
    assert data["current"]["revenue"] == 12000 and data["previous"]["revenue"] == 10000
    assert data["current"]["receipts"] is None
    assert chart(data, "revenue", "Bar").data[0].y[0] == 120
