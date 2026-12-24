# Backup and restore

## Download

As Admin, open Users and settings, choose Backup and download the SQLite file into protected storage. Use a unique name. The database is unencrypted and contains personal information, local messages, password hashes, settings, activity and saved predictions. Do not publish it. The SQLite online backup API copies committed data. The app removes login sessions from the copy and checks integrity and foreign keys before returning it. The backup event appears in the original database after the snapshot.

Keep separate trusted copies of raw workbooks, processed partitions, trained models, offline forecast runs and local configuration. The database download does not include these files. Allow space for a temporary database and memory for the download.

## Check an initialized shop or backup

Run these commands from the repository root. The first checks the current shop. Use the second with a trusted backup copy at the indicated path. Both open SQLite in read-only mode and print counts without account or customer details.

~~~powershell
.\.venv\Scripts\python.exe -m app.db.audit
.\.venv\Scripts\python.exe -m app.db.audit --backup data/restore-check/retainiq.sqlite3
~~~

Exit code 0 means the checks passed, 1 means a finding needs review and 2 means the audit could not finish. Use a matching schema version. A shop awaiting first Admin setup will report a missing active Admin. A backup should contain zero sessions. The audit checks stored formats and ledger consistency. It cannot verify password strength, identify every incorrect transaction or replace a restore rehearsal. Run during a quiet period because the full SQLite scan holds a read transaction.

On shared Windows computers review inherited permissions for the project folder, local settings, data, model files and backup destination. Keep access limited to trusted operators and required system accounts. Test changes with the account used to run RetainIQ. Git exclusions alone do not restrict access on disk.

## Verify a copy in isolation

1. Use only a trusted RetainIQ backup. Keep the original download unchanged. Copy it to a new, private folder under data, for example data/restore-check/retainiq.sqlite3. Never place the verification copy over the live file.
2. In PowerShell from the project root, run the following read-only checks. Check that integrity returns ok, foreign key violations and sessions are zero, and at least one active Admin exists. Compare totals with records from the backup time. Money is in pence.

~~~powershell
@"
from pathlib import Path
import sqlite3
path = Path("data/restore-check/retainiq.sqlite3").resolve(strict=True)
db = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
try:
    print("Integrity", db.execute("PRAGMA integrity_check").fetchall())
    print("Foreign key violations", len(db.execute("PRAGMA foreign_key_check").fetchall()))
    print("Sessions", db.execute("SELECT count(*) FROM sessions").fetchone()[0])
    print("Admins", db.execute("SELECT count(*) FROM users WHERE active=1 AND role='Admin'").fetchone()[0])
    print("Bills, sales, receipts, balances, stock", db.execute("""
        SELECT (SELECT count(*) FROM invoices),
               (SELECT sum(amount_pence) FROM items),
               (SELECT sum(amount_pence) FROM payments),
               (SELECT sum(balance_pence) FROM receivables),
               (SELECT sum(stock) FROM products)
    """).fetchone())
finally:
    db.close()
"@ | .\.venv\Scripts\python.exe -
~~~

3. Stop if the checks fail or figures differ unexpectedly. Use an application version compatible with the backup schema.

## Restore when deliberately switching databases

1. Arrange downtime and take a fresh backup of current data. Restoring an older snapshot makes later transactions and account changes unavailable in the restored application.
2. Stop Streamlit, imports, model jobs and any database browser. Preserve the current database and any matching journal, WAL and SHM files together in a separate, protected rollback folder. Confirm no old database or sidecar remains at the destination.
3. Copy the verified standalone database into data/retainiq.sqlite3. Do not mix journal files from different snapshots. Restart the app and sign in with an Admin account from the restored snapshot. Check settings, stock and financial totals. Review user permissions and stale predictions before resuming operations.
4. If validation fails, stop all connections, isolate the restored files and return the complete rollback set to its original location. Keep both snapshots until reconciliation is complete.
