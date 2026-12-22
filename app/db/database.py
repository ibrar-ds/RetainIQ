"""SQLite connections and atomic forward migrations for RetainIQ."""

import sqlite3
from pathlib import Path

from sqlalchemy import URL, create_engine, event
from sqlalchemy.engine import Engine

from app.config import ROOT

DATABASE = ROOT / "data" / "retainiq.sqlite3"
MIGRATIONS = ("001_initial.sql", "002_sessions.sql", "003_checkout.sql", "004_ledger.sql",
              "005_contact.sql", "006_product_images.sql")


def engine_for(path: Path = DATABASE) -> Engine:
    """Apply the same integrity settings to each pooled connection."""
    engine = create_engine(URL.create("sqlite", database=str(path.resolve())),
                           hide_parameters=True, connect_args={"timeout": 30})

    @event.listens_for(engine, "connect")
    def configure(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA temp_store=FILE")

    return engine


def migrate(engine: Engine) -> None:
    """Run the ordered, SQL files once, including DDL in the transaction."""
    with engine.begin() as conn:
        conn.exec_driver_sql("BEGIN IMMEDIATE")
        version = conn.exec_driver_sql("PRAGMA user_version").scalar_one()
        if not 0 <= version <= len(MIGRATIONS):
            raise ValueError("Unsupported database version")
        for i, filename in enumerate(MIGRATIONS[version:], version + 1):
            sql = Path(__file__).with_name(filename).read_text(encoding="utf-8")
            statement = ""
            for line in sql.splitlines(keepends=True):
                statement += line
                if sqlite3.complete_statement(statement):
                    conn.exec_driver_sql(statement)
                    statement = ""
            if statement.strip():
                raise ValueError(f"Incomplete SQL in {filename}")
            conn.exec_driver_sql(f"PRAGMA user_version={i}")
