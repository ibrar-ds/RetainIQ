"""Read-only local SQLite checks. Report counts only, never stored values."""

import argparse
from contextlib import closing
from pathlib import Path
import sqlite3

from app.db.database import DATABASE, MIGRATIONS


CHECKS = {
    "Missing active admin": """
        SELECT NOT EXISTS(SELECT 1 FROM users WHERE active=1 AND role='Admin')""",
    "Unexpected password storage format": """
        SELECT count(*) FROM users WHERE length(password_hash) != 60
        OR password_hash NOT GLOB '$2[aby]$[0-9][0-9]$*'
        OR substr(password_hash,8) GLOB '*[^A-Za-z0-9./]*'""",
    "Invalid session records": """
        SELECT count(*) FROM sessions s LEFT JOIN users u ON u.id=s.user_id
        WHERE u.active IS NOT 1 OR length(token_digest) != 64
           OR token_digest GLOB '*[^0-9a-f]*'""",
    "Missing session revocation trigger": """
        SELECT NOT EXISTS(SELECT 1 FROM sqlite_master WHERE type='trigger'
                          AND tbl_name='users' AND name='revoke_sessions')""",
    "Stock mismatches": """
        SELECT count(*) FROM products p WHERE p.source='live' AND p.stock IS NOT
        (SELECT coalesce(sum(delta),0) FROM stock_movements WHERE product_id=p.id)""",
    "Sale movement mismatches": """
        SELECT count(*) FROM (
            SELECT invoice_id,product_id FROM (
                SELECT invoice_id,product_id,quantity AS delta FROM items WHERE source='live'
                UNION ALL
                SELECT invoice_id,product_id,delta FROM stock_movements WHERE invoice_id IS NOT NULL
            ) GROUP BY invoice_id,product_id HAVING sum(delta) != 0
        )""",
    "Invoices without items": """
        SELECT count(*) FROM invoices i WHERE NOT EXISTS
        (SELECT 1 FROM items WHERE invoice_id=i.id)""",
    "Overpaid live bills": "SELECT count(*) FROM receivables WHERE balance_pence<0",
    "Missing or overpaid CSV lines": """
        SELECT count(*) FROM csv_invoices i WHERE paid_pence >
        coalesce((SELECT sum(quantity*unit_pence) FROM csv_items WHERE invoice=i.number),-1)""",
}


def inspect_database(path: Path, *, backup: bool = False) -> dict[str, int]:
    """Check one consistent snapshot of a trusted, initialized shop or backup."""
    uri = path.resolve(strict=True).as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        if db.execute("PRAGMA user_version").fetchone()[0] != len(MIGRATIONS):
            raise ValueError("Database schema differs from the application.")
        if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            return {"SQLite integrity failure": 1}
        findings = {"Foreign key violations": sum(1 for _ in db.execute("PRAGMA foreign_key_check"))}
        for label, sql in CHECKS.items():
            findings[label] = db.execute(sql).fetchone()[0]
        if backup:
            findings["Sessions in backup"] = db.execute("SELECT count(*) FROM sessions").fetchone()[0]
        return findings


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backup", type=Path, help="Check a trusted backup instead of the shop.")
    args = parser.parse_args()
    try:
        results = inspect_database(args.backup or DATABASE, backup=args.backup is not None)
    except (OSError, sqlite3.Error, ValueError):
        print("Audit incomplete. Check file access, SQLite integrity and schema version.")
        return 2
    for label, count in results.items():
        print(f"{label}: {count}")
    return int(any(results.values()))


if __name__ == "__main__":
    raise SystemExit(main())
