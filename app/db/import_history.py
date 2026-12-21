"""Import the Step 04 snapshot into SQLite without changing shop balances."""

from pathlib import Path
from time import perf_counter

from sqlalchemy.engine import Engine

from app.analytics.workbook import CACHE
from app.db.database import DATABASE, engine_for, migrate

STAGING = """
CREATE TEMP TABLE incoming (
    sheet INTEGER NOT NULL, source_row INTEGER NOT NULL, number TEXT NOT NULL,
    code TEXT NOT NULL, description TEXT, customer TEXT, country TEXT,
    sold_at TEXT NOT NULL, quantity INTEGER NOT NULL,
    mills INTEGER NOT NULL, pence INTEGER NOT NULL,
    PRIMARY KEY(sheet,source_row)
) STRICT, WITHOUT ROWID
"""


def batches(folder: Path, size: int):
    """Read included lines from exactly two partitions in bounded batches."""
    import duckdb

    with duckdb.connect(config={"threads": 2}) as db:
        for sheet in (1, 2):
            db.read_parquet(str(folder / f"lines{sheet}.parquet")).create_view("part", replace=True)
            cursor = db.execute("""
                SELECT CASE WHEN sheet=? THEN sheet END, source_row, invoice, stock_code,
                       description, CASE WHEN identified THEN customer_id END, country,
                       cast(invoice_date AS VARCHAR), quantity,
                       CASE WHEN price=round(price,3) THEN cast(price*1000 AS BIGINT) END,
                       amount_pence
                FROM part WHERE included
            """, [sheet])
            while rows := cursor.fetchmany(size):
                yield rows


def import_history(engine: Engine, folder: Path = CACHE, size: int = 10000) -> dict:
    """Import a complete snapshot atomically. Reject changed or missing historical rows."""
    if size < 1:
        raise ValueError("Positive batch size required")
    with engine.begin() as conn:
        run = conn.exec_driver_sql
        run("BEGIN IMMEDIATE")
        run(STAGING)
        for rows in batches(folder, size):
            run("INSERT INTO incoming VALUES (?,?,?,?,?,?,?,?,?,?,?)", rows)
        run("CREATE INDEX incoming_number ON incoming(number)")
        if run("""
            SELECT 1 FROM incoming GROUP BY number
            HAVING count(DISTINCT coalesce(customer,''))>1
                OR count(DISTINCT coalesce(country,''))>1
                OR count(DISTINCT date(sold_at))>1 LIMIT 1
        """).first():
            raise ValueError("Conflicting invoice headers")
        run("""
            INSERT INTO products(source,code,name)
            SELECT 'retail_ii',code,max(description) FROM incoming GROUP BY code
            ON CONFLICT(source,code) DO NOTHING
        """)
        run("""
            INSERT INTO customers(source,code)
            SELECT DISTINCT 'retail_ii',customer FROM incoming WHERE customer IS NOT NULL
            ON CONFLICT(source,code) DO NOTHING
        """)
        run("""
            INSERT INTO invoices(source,number,customer_id,issued_at,country)
            SELECT 'retail_ii',s.number,c.id,min(s.sold_at),s.country
            FROM incoming s LEFT JOIN customers c ON c.source='retail_ii' AND c.code=s.customer
            GROUP BY s.number
            ON CONFLICT(source,number) DO NOTHING
        """)
        added = run("""
            INSERT INTO items(source,invoice_id,product_id,sheet,source_row,sold_at,
                              description,quantity,unit_millipounds,amount_pence)
            SELECT 'retail_ii',i.id,p.id,s.sheet,s.source_row,s.sold_at,s.description,
                   s.quantity,s.mills,s.pence
            FROM incoming s JOIN invoices i ON i.source='retail_ii' AND i.number=s.number
            JOIN products p ON p.source='retail_ii' AND p.code=s.code
            WHERE true ON CONFLICT(sheet,source_row) DO NOTHING
        """).rowcount
        if run("""
            SELECT 1 FROM items t
            JOIN invoices i ON i.id=t.invoice_id JOIN products p ON p.id=t.product_id
            LEFT JOIN customers c ON c.id=i.customer_id
            LEFT JOIN incoming s ON s.sheet=t.sheet AND s.source_row=t.source_row
            WHERE t.source='retail_ii' AND
                (s.sheet IS NULL OR i.number<>s.number OR p.code<>s.code OR
                 c.code IS NOT s.customer OR i.country IS NOT s.country OR
                 t.description IS NOT s.description OR t.quantity<>s.quantity OR
                 t.sold_at<>s.sold_at OR t.unit_millipounds<>s.mills OR t.amount_pence<>s.pence)
            LIMIT 1
        """).first():
            raise ValueError("Historical snapshot changed. Review before rebuilding.")
        if run("""
            SELECT 1 FROM (SELECT number,min(sold_at) AS issued,sum(pence) AS total
                           FROM incoming GROUP BY number) s
            JOIN invoices i ON i.number=s.number AND i.source='retail_ii'
            JOIN invoice_totals v ON v.id=i.id
            WHERE v.total_pence<>s.total OR i.issued_at<>s.issued LIMIT 1
        """).first():
            raise ValueError("Invoice reconciliation failed")
        expected = run("SELECT count(*),coalesce(sum(pence),0) FROM incoming").one()
        actual = run("""SELECT count(*),coalesce(sum(amount_pence),0)
                        FROM items WHERE source='retail_ii'""").one()
        if expected != actual or run("PRAGMA foreign_key_check").first():
            raise ValueError("Row, amount or foreign key mismatch")
        run("DROP TABLE incoming")
        if added:
            run("INSERT INTO audit_events(action,details) VALUES ('import_retail_ii',?)",
                (f"{added} lines",))
        return {"added": added, "lines": actual[0], "pence": actual[1]}


if __name__ == "__main__":
    start = perf_counter()
    DATABASE.parent.mkdir(parents=True, exist_ok=True)
    engine = engine_for()
    migrate(engine)
    print(import_history(engine), round(perf_counter() - start, 2), "seconds")
