"""Read the delivered bytes back. Never use real customers or model files."""

import csv
from datetime import date, timedelta
from decimal import Decimal
from functools import partial
from io import BytesIO, StringIO
import json
import secrets

from openpyxl import load_workbook
import pytest

from app.db.database import engine_for, migrate
from app.services import auth, reports as r

def test_overview(shop, monkeypatch):
    db, token, staff = shop
    with pytest.raises(PermissionError):
        r.overview(db, staff, r.Filters("Sales", "live"))
    for kind, expected in [("Sales", (2, 2)), ("Inventory", (1, 1)),
                           ("Customer ledger", (1, 2)), ("Churn", (0, 1))]:
        _, indicators = r.overview(db, token, r.Filters(kind, "live"))
        assert indicators[0][1:3] == expected
    _, indicators = r.overview(db, token, r.Filters("Sales", "live", DAY, DAY))
    assert indicators[0][1:3] == (1, 1)
    monkeypatch.setattr(r, "_records", lambda *_: ((i, 1, 1, i) for i in range(30)))
    rows, indicators = r.overview(db, token, r.Filters("Sales", "live"))
    assert len(rows) == 21 and indicators[0][1:3] == (29, 30)
    result = r.summary(db, token, r.Filters("Sales", "live"))
    assert result.count == 30 and result.totals["Net sales"] == 435


def test_daily_sales_count_bills_once_even_with_identical_timestamps(shop):
    db, *_ = shop
    with db.begin() as conn:
        run = conn.exec_driver_sql
        run("UPDATE invoices SET issued_at='2024-02-29 23:59:59' WHERE id=2")
        run("""INSERT INTO items(source,invoice_id,product_id,sold_at,quantity,
               unit_millipounds,amount_pence)
               VALUES ('live',1,1,'2024-02-29 23:59:59',1,1000,100)""")
        assert list(r._sales(run, "live", (DAY, DAY))) == [("2024-02-29", 2, 5, 5036)]


def test_filtered_totals(shop):
    db, token, staff = shop
    def totals(kind, code=""):
        return r.summary(db, token, r.Filters(kind, "live", code=code)).totals
    with pytest.raises(PermissionError):
        r.summary(db, staff, r.Filters("Sales", "live"))
    assert totals("Customer ledger")["Balance"] == Decimal("14.68")
    assert totals("Unpaid bills")["Paid"] == 10
    assert totals("Forecast") == {"Estimated units": 8.5, "Estimated sales": 40.9}
    assert totals("Forecast", "0007") == {"Product units": 8.5}
    assert totals("Churn") == {"High risk": 0, "Estimated exposure": 600}
    assert totals("Inventory") == {"Active products": 1, "Out of stock": 0}
    with db.begin() as conn:
        conn.exec_driver_sql("INSERT INTO products(source,code) VALUES ('retail_ii','X')")
    result = r.summary(db, token, r.Filters("Inventory", "retail_ii"))
    assert "Out of stock" not in result.totals


DAY = date(2024, 2, 29)
NEXT = DAY + timedelta(days=1)


@pytest.fixture
def shop(tmp_path):
    engine = engine_for(tmp_path / "exports.sqlite3")
    migrate(engine)
    password = secrets.token_urlsafe()
    auth.create_admin(engine, "Owner", password)
    admin = auth.login(engine, "Owner", password)
    auth.create_staff(engine, admin, "Clerk", password)
    staff = auth.login(engine, "Clerk", password)
    with engine.begin() as conn:
        run = conn.exec_driver_sql
        run("INSERT INTO customers(source,code,name) VALUES ('live','00123','علی, José')")
        run("""INSERT INTO products(source,code,name,stock,cost_pence)
               VALUES ('live','0007',?,10,555)""", (" \t=1+1",))
        for i, stamp in enumerate(("2024-02-29 23:59:59", "2024-03-01 00:00:00"), 1):
            run("""INSERT INTO invoices(source,number,customer_id,issued_at)
                   VALUES ('live',?,1,?)""", (f"00{i}", stamp))
            run("""INSERT INTO items(source,invoice_id,product_id,sold_at,quantity,
                   unit_millipounds,amount_pence) VALUES ('live',?,1,?,2,12340,2468)""",
                (i, stamp))
            run("INSERT INTO payments(invoice_id,amount_pence,method) VALUES (?,?,'Cash')",
                (i, 1000 if i == 1 else 2468))
        run("INSERT INTO model_versions(task,version) VALUES ('churn','V1')")
        run("INSERT INTO settings VALUES ('churn:live',?)",
            (json.dumps(dict(version="V1", cutoff=str(DAY), failed=True)),))
        run("""INSERT INTO predictions(customer_id,model_id,cutoff,probability,exposure_pence,
               explanation) VALUES (1,1,?,0.6,60000,?)""",
            (str(DAY), json.dumps(dict(spend=100000, shap={"a": 0.2}, base=0))))
        series = [dict(target=label, code=code, method="Naive", history=[1])
                  for label, code in [("Revenue", None), ("Units", None), ("Products", "0007")]]
        run("INSERT INTO model_versions(task,version,metadata_json) VALUES ('forecast','V2',?)",
            (json.dumps(dict(series=series, source="live", latest=2, cutoff=str(DAY),
                             validated=False)),))
        run("INSERT INTO settings VALUES ('forecast:live','2')")
        for i in (1, 2):
            for pid, money in [(None, 2045), (1, None)]:
                run("""INSERT INTO forecasts(product_id,model_id,cutoff,target_date,units,
                       revenue_pence) VALUES (?,2,?,?,4.25,?)""",
                    (pid, str(DAY), str(DAY+timedelta(days=i)), money))
    yield engine, admin, staff
    engine.dispose()


def reopen(content, fmt):
    if fmt == "csv":
        return list(csv.reader(StringIO(content.decode("utf-8-sig"))))
    book = load_workbook(BytesIO(content))
    assert not any(cell.data_type == "f" for row in book.active for cell in row)
    data = [list(row) for row in book.active.values]
    book.close()
    return data


@pytest.mark.parametrize("fmt", r.FORMATS)
def test_exports(shop, fmt):
    db, token, _ = shop

    def read(kind, day=DAY, code=""):
        f = r.Filters(kind, "live", day, day, code)
        data = reopen(r.download(db, token, f, fmt), fmt)
        assert data[0] == list(r.HEADERS[kind])
        assert len(data) == 1 + len(r.preview(db, token, f))
        return data[1:]

    sales, = read("Sales")
    assert sales[0] == str(DAY) and int(sales[2]) == 2
    assert Decimal(str(sales[3])) == Decimal("24.68")
    ledger, = read("Customer ledger", code="00123")
    assert ledger[1:4] == ["001", "00123", "علی, José"]
    assert Decimal(str(ledger[6])) == Decimal("14.68")
    assert read("Unpaid bills") == [ledger]
    assert not read("Unpaid bills", NEXT)
    assert not read("Customer ledger", code="123")
    item, = read("Inventory", None)
    assert item[:2] == ["0007", "' \t=1+1"]
    assert float(item[8]) == 5.55
    buyer, = read("Churn")
    assert buyer[3] in (90, "90") and buyer[4] == "00123" and float(buyer[-1]) == 600
    assert not read("Churn", NEXT)
    product, = read("Forecast", NEXT, "0007")
    assert product[0] == str(NEXT) and Decimal(str(product[-2])) == Decimal("4.25")
    assert float(read("Forecast", NEXT)[0][-1]) == 20.45
    with db.begin() as conn:
        conn.exec_driver_sql("UPDATE customers SET blocked=1,block_reason='test'")
    assert not read("Customer ledger") and not read("Churn") and not read("Unpaid bills")
    assert read("Sales") == [sales]


def test_denied_download(shop):
    db, admin, staff = shop
    for kind in r.HEADERS:
        filters = r.Filters(kind, "live")
        with pytest.raises(PermissionError):
            r.preview(db, staff, filters)
        for fmt in r.FORMATS:
            with pytest.raises(PermissionError):
                r.download(db, staff, filters, fmt)
    with pytest.raises(ValueError):
        r.download(db, admin, r.Filters("Sales", "live", NEXT, DAY), "csv")
    deferred = partial(r.download, db, admin, filters, "xlsx")
    auth.logout(db, admin)
    with pytest.raises(PermissionError):
        deferred()


@pytest.mark.parametrize("text", ["=2+2", " +1", "-4", "@x", "\tvalue", "\r\n=0", "\ufeff＝3"])
def test_formula_like_text(text):
    assert r._safe(text).startswith("'")
    assert r._safe(-4) == -4


def test_csv_source_and_workbook_refund(shop):
    from app.services import history_csv

    db, token, _ = shop
    data = history_csv.TEMPLATE + "003,2024-02-29,00123,Buyer,,,Bag,2,5,3\n"
    history_csv.process(db, token, data.encode(), commit=True)
    f = r.Filters("Unpaid bills", "csv", DAY, DAY)
    assert r.preview(db, token, f)[0][6] == 7
    assert r.preview(db, token, r.Filters("Sales", "csv"))[0][3] == 10
    with db.begin() as conn:
        run = conn.exec_driver_sql
        run("INSERT INTO customers(source,code) VALUES ('retail_ii','00123')")
        run("INSERT INTO products(source,code) VALUES ('retail_ii','0007')")
        run("""INSERT INTO invoices(source,number,customer_id,issued_at)
               VALUES ('retail_ii','C001',2,'2011-12-09')""")
        run("""INSERT INTO items(source,invoice_id,product_id,sheet,source_row,sold_at,
               quantity,unit_millipounds,amount_pence)
               VALUES ('retail_ii',3,2,1,2,'2011-12-09',-1,1000,-100)""")
    ledger = r.Filters("Customer ledger", "retail_ii")
    for fmt in r.FORMATS:
        row = reopen(r.download(db, token, ledger, fmt), fmt)[1]
        assert float(row[4]) == -1 and not row[5] and not row[6] and row[7] == "Unknown"
    assert not r.preview(db, token, r.Filters("Unpaid bills", "retail_ii"))
