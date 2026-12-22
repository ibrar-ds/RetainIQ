"""Authorized checkout. Quantities and prices are rechecked under the write lock."""

from contextlib import contextmanager
from datetime import datetime, timezone
from hashlib import sha256
import json
import re
from uuid import uuid4

from sqlalchemy.engine import Engine

from app.services import auth, inventory

METHODS = ("Cash", "Card", "Bank transfer", "Mobile wallet")


@contextmanager
def access(engine: Engine, token: str, write=False):
    with engine.begin() as conn:
        conn.exec_driver_sql("BEGIN IMMEDIATE" if write else "BEGIN")
        actor = auth._account(conn, token)
        if actor and "Sales entry" in actor.pages:
            yield conn, actor
            return
        auth._event(conn, "access_denied", actor.id if actor else None, "Sales entry")
    raise PermissionError("Sign in again to use Sales entry.")


def fingerprint(value) -> str:
    data = json.dumps(value, sort_keys=True, separators=(",", ":"))
    return sha256(data.encode()).hexdigest()


def _lookup(conn, query):
    rows = conn.exec_driver_sql("""
        SELECT code,name FROM customers WHERE source='live' AND blocked=0
        AND (code=? COLLATE NOCASE OR phone=? OR name=? COLLATE NOCASE)
        ORDER BY code=? COLLATE NOCASE DESC LIMIT 2
    """, (query, query, query, query)).all()
    if len(rows) > 1 and rows[0].code.upper() != query.upper():
        raise ValueError("Several matches. Enter the exact customer code.")
    return dict(rows[0]._mapping) if rows else None


def find_customer(engine, token, query):
    """Return minimal confirmation only, never balances or contact lists."""
    with access(engine, token) as (conn, _):
        return _lookup(conn, inventory._text(query, "a customer identifier", True))


def products(engine, token):
    with access(engine, token) as (conn, _):
        return [dict(row) for row in conn.exec_driver_sql("""
            SELECT id,code,name,stock,selling_pence,active,expiry,
                   EXISTS(SELECT 1 FROM product_images i WHERE i.product_id=products.id) AS has_photo
            FROM products
            WHERE source='live' AND active=1 AND stock>0 AND selling_pence>0 ORDER BY code
        """).mappings()]


def _customer(conn, code, details):
    row = conn.exec_driver_sql("""
        SELECT id,blocked FROM customers WHERE source='live' AND code=? COLLATE NOCASE
    """, (code,)).first()
    if row:
        if row.blocked or details is not None:
            raise ValueError("Customer unavailable or code already in use.")
        return row.id
    if details is None:
        raise ValueError("Find a current customer or create a new one.")
    name, phone, location = (inventory._text(details.get(k), k, True)
                             for k in ("name", "phone", "location"))
    email = inventory._text(details.get("email", ""), "email")
    if not re.fullmatch(r"[+]?\d[\d ()-]{5,23}", phone):
        raise ValueError("Enter a valid contact number.")
    if email and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise ValueError("Enter a valid email address.")
    return conn.exec_driver_sql("""
        INSERT INTO customers(source,code,name,phone,location,email)
        VALUES ('live',?,?,?,?,?)
    """, (code, name, phone, location, email or None)).lastrowid


def checkout(engine: Engine, token: str, request_id: str, code: str, cart: list,
             paid: str, method: str, details: dict | None = None) -> dict:
    """Cart rows are (product ID, units, displayed unit pence). Retry keys bind to one sale."""
    with access(engine, token, write=True) as (conn, actor):
        key = inventory._text(request_id, "a submission key", True)
        code = inventory._text(code, "a customer code", True, 48).upper()
        if method not in METHODS or not cart:
            raise ValueError("Choose a payment method and at least one item.")
        payment = inventory._pence(paid, 0)
        digest = fingerprint([actor.id, code, cart, payment, method, details])
        run = conn.exec_driver_sql
        previous = run("""
            SELECT c.fingerprint,i.number,v.total_pence FROM checkouts c
            JOIN invoices i ON i.id=c.invoice_id JOIN invoice_totals v ON v.id=i.id
            WHERE c.request_id=?
        """, (key,)).first()
        if previous:
            if previous.fingerprint != digest:
                raise ValueError("This submission was already used. Start a new bill.")
            total, number = previous.total_pence, previous.number
        else:
            customer = _customer(conn, code, details)
            number = "INV-" + uuid4().hex.upper()
            now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
            bill = run("""
                INSERT INTO invoices(source,number,customer_id,issued_at,user_id)
                VALUES ('live',?,?,?,?)
            """, (number, customer, now, actor.id)).lastrowid
            total = 0
            for pid, qty, quoted in cart:
                inventory._integer(pid, "product ID", 1)
                inventory._integer(qty, "quantity", 1)
                item = run("""
                    SELECT name,stock,selling_pence FROM products
                    WHERE id=? AND source='live' AND active=1
                """, (pid,)).first()
                if not item or item.stock is None or item.stock < qty:
                    raise ValueError("Item unavailable or insufficient stock.")
                if not item.selling_pence or item.selling_pence != quoted:
                    raise ValueError("Price changed. Review the bill and submit again.")
                amount = qty * item.selling_pence
                total += amount
                if total > 10**15:
                    raise ValueError("Bill exceeds the supported total.")
                run("""
                    INSERT INTO items(source,invoice_id,product_id,sold_at,description,quantity,
                                      unit_millipounds,amount_pence) VALUES ('live',?,?,?,?,?,?,?)
                """, (bill, pid, now, item.name, qty, item.selling_pence * 10, amount))
                inventory._movement(conn, actor, pid, -qty, "Sale", invoice_id=bill)
            if payment > total:
                raise ValueError("Payment exceeds the bill total.")
            if payment:
                run("""
                    INSERT INTO payments(invoice_id,amount_pence,method,user_id)
                    VALUES (?,?,?,?)
                """, (bill, payment, method, actor.id))
            run("INSERT INTO checkouts(request_id,invoice_id,fingerprint,method,paid_pence) "
                "VALUES (?,?,?,?,?)", (key, bill, digest, method, payment))
            auth._event(conn, "bill_saved", actor.id, f"invoice={bill}")
        return dict(number=number, total=total, paid=payment, balance=total-payment)
