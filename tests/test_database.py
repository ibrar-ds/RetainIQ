"""Temporary SQLite databases with synthetic sales, refunds and live controls."""

from decimal import Decimal

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from sqlalchemy.exc import IntegrityError

from app.db.database import engine_for, migrate
from app.db.audit import inspect_database
from app.db.import_history import import_history


@pytest.fixture
def engine(tmp_path):
    database = engine_for(tmp_path / "test.sqlite3")
    migrate(database)
    migrate(database)
    yield database
    database.dispose()


def test_audit_does_not_create_missing_files(tmp_path):
    path = tmp_path / "missing.sqlite3"
    with pytest.raises(FileNotFoundError):
        inspect_database(path)
    assert not path.exists()


def test_read_only_audit_detects_inconsistent_records(engine, tmp_path):
    path = tmp_path / "test.sqlite3"
    with engine.begin() as conn:
        run = conn.exec_driver_sql
        run("INSERT INTO users(username,role,password_hash) VALUES ('demo','Staff',?)", ("x"*60,))
        run("INSERT INTO products(source,code,stock) VALUES ('live','P',5)")
        run("INSERT INTO invoices(source,number,issued_at) VALUES ('live','1','2026-01-01')")
        run("""INSERT INTO items(source,invoice_id,product_id,sold_at,quantity,
               unit_millipounds,amount_pence) VALUES ('live',1,1,'2026-01-01',1,1000,100)""")
        run("INSERT INTO payments(invoice_id,amount_pence,method) VALUES (1,200,'Cash')")
    before = path.read_bytes()
    results = inspect_database(path)
    assert path.read_bytes() == before
    assert results["Missing active admin"] == 1
    assert results["Unexpected password storage format"] == 1
    assert results["Stock mismatches"] == results["Sale movement mismatches"] == 1
    assert results["Overpaid live bills"] == 1
    assert results["Foreign key violations"] == 0


def snapshot(folder, price="1.125", pence=113):
    sale = dict(sheet=1, source_row=2, invoice="001", stock_code="007", description="Bag",
                customer_id="004", identified=True, country="UK", invoice_date="2011-01-01 10:00",
                quantity=1, price=Decimal(price), amount_pence=pence, included=True)
    second = dict(sale, source_row=3, invoice_date="2011-01-01 10:02")
    pq.write_table(pa.Table.from_pylist([sale, second]), folder / "lines1.parquet")
    refund = dict(sale, sheet=2, invoice="C02", identified=False, customer_id=None,
                  quantity=-1, amount_pence=-pence)
    pq.write_table(pa.Table.from_pylist([refund, dict(refund, source_row=3, included=False)]),
                   folder / "lines2.parquet")


def test_photo_upgrade_preserves_existing_products(tmp_path, monkeypatch):
    from app.db import database

    db = engine_for(tmp_path / "previous.sqlite3")
    with monkeypatch.context() as patch:
        patch.setattr(database, "MIGRATIONS", database.MIGRATIONS[:5])
        migrate(db)
    with db.begin() as conn:
        conn.exec_driver_sql("INSERT INTO products(source,code,stock) VALUES ('live','OLD',7)")
    migrate(db)
    migrate(db)
    with db.connect() as conn:
        assert conn.exec_driver_sql("SELECT stock FROM products WHERE code='OLD'").scalar_one() == 7
        assert conn.exec_driver_sql("SELECT count(*) FROM product_images").scalar_one() == 0
    db.dispose()


def test_connections_and_constraints(engine):
    with engine.connect() as a, engine.connect() as b:
        for con in (a, b):
            assert con.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1
            assert con.exec_driver_sql("PRAGMA user_version").scalar() == 6
    with engine.begin() as con:
        for statement in (
            "INSERT INTO products(source,code,stock) VALUES ('live','X',-1)",
            "INSERT INTO products(source,code,stock) VALUES ('retail_ii','X',5)",
            "INSERT INTO payments(invoice_id,amount_pence,method) VALUES (999,100,'cash')",
            "INSERT INTO invoices(source,number,issued_at,currency) VALUES "
            "('live','1','2020-01-01','USD')",
        ):
            with pytest.raises(IntegrityError):
                con.exec_driver_sql(statement)


def test_repeat_and_isolation(engine, tmp_path):
    snapshot(tmp_path)
    with engine.begin() as con:
        con.exec_driver_sql("INSERT INTO products(source,code,stock) VALUES ('live','007',7)")
    assert import_history(engine, tmp_path, 1) == {"added": 3, "lines": 3, "pence": 113}
    assert import_history(engine, tmp_path)["added"] == 0
    with engine.begin() as con:
        run = con.exec_driver_sql
        assert run("SELECT stock FROM products WHERE source='live'").scalar() == 7
        assert run("SELECT code,name,phone FROM customers").one() == ("004", None, None)
        assert run("SELECT total_pence FROM invoice_totals ORDER BY 1").scalars().all() == [-113, 226]
        assert run("SELECT count(*) FROM invoices WHERE customer_id IS NULL").scalar() == 1
        for table in ("payments", "stock_movements", "receivables"):
            assert run(f"SELECT count(*) FROM {table}").scalar() == 0
        with pytest.raises(IntegrityError):
            run("INSERT INTO payments(invoice_id,amount_pence,method) VALUES (1,100,'cash')")
    snapshot(tmp_path, "2.00", 200)
    with pytest.raises(ValueError, match="snapshot changed"):
        import_history(engine, tmp_path)
    with engine.connect() as con:
        assert con.exec_driver_sql("SELECT sum(amount_pence) FROM items").scalar() == 113


def test_rollback_and_retry(engine, tmp_path):
    snapshot(tmp_path, pence=999)
    with pytest.raises(IntegrityError):
        import_history(engine, tmp_path, 1)
    with engine.connect() as con:
        for table in ("invoices", "products", "customers", "items", "audit_events"):
            assert con.exec_driver_sql(f"SELECT count(*) FROM {table}").scalar() == 0
    snapshot(tmp_path)
    assert import_history(engine, tmp_path)["added"] == 3
