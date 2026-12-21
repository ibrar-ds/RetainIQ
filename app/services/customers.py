"""Admin-only ledger, scoped by source so historical codes never identify live debts."""

from contextlib import contextmanager
from datetime import date, timedelta
import json

from app.services import auth, inventory, sales

SOURCES = {"live": "Live shop", "retail_ii": "Workbook", "csv": "CSV history"}
PERIODS = ("This month", "Last month", "This year", "All time")


@contextmanager
def _access(engine, token, write=False):
    with engine.begin() as conn:
        conn.exec_driver_sql("BEGIN IMMEDIATE" if write else "BEGIN")
        actor = auth._account(conn, token)
        if actor and actor.role == "Admin":
            yield conn.exec_driver_sql, actor, conn
            return
        auth._event(conn, "access_denied", actor.id if actor else None, "Customers and bills")
    raise PermissionError("Admin access required.")


def _profile(run, source, code, blocked=False):
    row = run("""SELECT * FROM ledger_customers WHERE source=? AND code=? AND blocked=?""",
              (source, code, int(blocked))).mappings().first()
    if not row:
        raise ValueError("Customer unavailable. Refresh the list.")
    return dict(row)


def search(engine, token, source, query="", *, blocked=False):
    """Substring search, including phone digits with optional formatting."""
    with _access(engine, token) as (run, _, _):
        query = inventory._text(query, "search", limit=120).casefold()
        digits = "".join(ch for ch in query if ch.isdigit())
        rows = run("""SELECT code,name,phone,block_reason FROM ledger_customers
                      WHERE source=? AND blocked=? ORDER BY code""", (source, int(blocked)))
        return [dict(row) for row in rows.mappings()
                if query in row.code.casefold() or query in (row.name or "").casefold()
                or (digits and all(ch in "+-() 0123456789" for ch in query)
                    and digits in "".join(ch for ch in row.phone or "" if ch.isdigit()))]


def _bill(row):
    bill = dict(row)
    paid, total = bill["paid"], bill["total"]
    bill["due"] = None if paid is None else total - paid
    bill["status"] = ("Unknown" if paid is None else "Paid" if paid == total
                      else "Partial" if paid else "Unpaid")
    return bill


def account(engine, token, source, code):
    """All totals use signed line pence. Missing workbook payments stay unknown."""
    with _access(engine, token) as (run, _, _):
        profile = _profile(run, source, code)
        rows = run("""SELECT * FROM visible_bills WHERE source=? AND code=?
                      ORDER BY issued_at DESC,number DESC""", (source, code))
        bills = [_bill(row) for row in rows.mappings()]
        paid = None if source == "retail_ii" else sum(b["paid"] for b in bills)
        total = sum(b["total"] for b in bills)
        return dict(profile=profile, bills=bills, total=total, paid=paid,
                    due=None if paid is None else total-paid)


def bills(engine, token, source, query="", status="All", offset=0):
    """Read at most 51 matching rows. The extra row indicates another page."""
    with _access(engine, token) as (run, _, _):
        query = inventory._text(query, "invoice search")
        inventory._integer(offset, "offset")
        filters = {"All": "1", "Paid": "paid=total", "Partial": "paid>0 AND paid<total",
                   "Unpaid": "paid=0 AND total>0", "Unknown": "paid IS NULL"}
        if status not in filters:
            raise ValueError("Invalid payment status.")
        rows = run(f"""SELECT * FROM visible_bills
                       WHERE source=? AND instr(lower(number),lower(?)) AND {filters[status]}
                       ORDER BY issued_at DESC,number DESC LIMIT 51 OFFSET ?""",
                   (source, query, offset))
        return [_bill(row) for row in rows.mappings()]


def detail(engine, token, source, number):
    with _access(engine, token) as (run, _, _):
        row = run("SELECT * FROM visible_bills WHERE source=? AND number=?",
                  (source, number)).mappings().first()
        if not row:
            raise ValueError("Bill unavailable.")
        result = _bill(row)
        if source == "csv":
            items = run("""SELECT product AS code,quantity,unit_pence*10 AS mills,
                           quantity*unit_pence AS amount FROM csv_items
                           WHERE invoice=? ORDER BY line""", (number,))
        else:
            items = run("""SELECT p.code,t.description,t.quantity,t.unit_millipounds AS mills,
                                  t.amount_pence AS amount FROM invoices i JOIN items t
                           ON i.id=t.invoice_id JOIN products p ON t.product_id=p.id
                           WHERE i.source=? AND i.number=? ORDER BY t.id""", (source, number))
        result["items"] = [dict(r) for r in items.mappings()]
        result["payments"] = []
        if source == "live":
            result["payments"] = [dict(r) for r in run("""
                SELECT p.paid_at,p.method,p.amount_pence FROM payments p
                JOIN invoices i ON i.id=p.invoice_id WHERE i.source='live' AND i.number=?
                ORDER BY p.paid_at,p.id""", (number,)).mappings()]
        return result


def top(engine, token, source, period, as_of: date):
    """Rank by net purchases including returns through the selected calendar day."""
    with _access(engine, token) as (run, _, _):
        first = as_of.replace(day=1)
        start = {"This month": first, "Last month": (first-timedelta(days=1)).replace(day=1),
                 "This year": first.replace(month=1), "All time": date.min}
        if period not in start:
            raise ValueError("Invalid period.")
        end = first if period == "Last month" else as_of+timedelta(days=1)
        rows = run("""SELECT b.code,c.name,count(*) AS invoices,sum(b.total) AS total,
                             sum(b.paid) AS paid FROM visible_bills b JOIN ledger_customers c
                      ON c.source=b.source AND c.code=b.code
                      WHERE b.source=? AND b.issued_at>=? AND b.issued_at<? AND c.blocked=0
                      GROUP BY b.code,c.name HAVING sum(b.total)>0
                      ORDER BY total DESC,b.code LIMIT 5""",
                   (source, start[period].isoformat(), end.isoformat()))
        return [_bill(r) for r in rows.mappings()]


def set_blocked(engine, token, source, code, blocked: bool, reason: str):
    with _access(engine, token, True) as (run, actor, conn):
        reason = inventory._text(reason, "a reason", True, 250)
        _profile(run, source, code, not blocked)
        if source == "csv":
            if blocked:
                run("INSERT INTO csv_blocks(code,reason) VALUES (?,?)", (code, reason))
            else:
                run("DELETE FROM csv_blocks WHERE code=?", (code,))
        else:
            run("UPDATE customers SET blocked=?,block_reason=? WHERE source=? AND code=?",
                (int(blocked), reason if blocked else None, source, code))
        auth._event(conn, "customer_blocked" if blocked else "customer_unblocked", actor.id,
                    json.dumps(dict(source=source, code=code, reason=reason)))


def settle(engine, token, number, amount, method, request_id, *, expected_due=None):
    """Settle live invoices under a write lock. An identical retry returns the same ID."""
    with _access(engine, token, True) as (run, actor, conn):
        key = inventory._text(request_id, "payment reference", True)
        pence = inventory._pence(amount, 0)
        if not pence or method not in sales.METHODS:
            raise ValueError("Choose a payment method and enter a positive amount.")
        invoice = run("""SELECT i.id,r.balance_pence FROM invoices i
                        JOIN customers c ON c.id=i.customer_id JOIN receivables r ON r.id=i.id
                        WHERE i.source='live' AND i.number=? AND c.blocked=0""", (number,)).first()
        if not invoice:
            raise ValueError("Live invoice unavailable.")
        previous = run("""SELECT id,invoice_id,amount_pence,method,user_id FROM payments
                          WHERE request_id=?""", (key,)).first()
        if previous:
            if previous[1:] != (invoice.id, pence, method, actor.id):
                raise ValueError("Payment reference already used.")
            return previous.id
        if expected_due is not None and expected_due != invoice.balance_pence:
            raise ValueError("Balance changed. Refresh the bill before paying.")
        if pence > invoice.balance_pence:
            raise ValueError("Payment exceeds the outstanding balance.")
        pid = run("""INSERT INTO payments(invoice_id,amount_pence,method,user_id,request_id)
                     VALUES (?,?,?,?,?)""", (invoice.id, pence, method, actor.id, key)).lastrowid
        auth._event(conn, "payment_recorded", actor.id, f"invoice={invoice.id} payment={pid}")
        return pid
