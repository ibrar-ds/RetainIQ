"""Validate historical invoices without entering the live checkout ledger."""

import csv
from datetime import date
from io import StringIO

from app.services import inventory, sales, auth

COLUMNS = ("invoice", "date", "customer_code", "name", "phone", "location",
           "product", "quantity", "price", "paid")
TEMPLATE = ",".join(COLUMNS) + "\r\n"
MAX_BYTES = 5_000_000


def _parse(data: bytes):
    if len(data) > MAX_BYTES:
        raise ValueError("Maximum file size is 5 MB.")
    reader = csv.reader(StringIO(data.decode("utf-8-sig"), newline=""), strict=True)
    headers = [h.strip().lower().replace(" ", "_") for h in next(reader, [])]
    if sorted(headers) != sorted(COLUMNS):
        raise ValueError("Use each template column exactly once: " + ", ".join(COLUMNS))
    bills, errors = {}, []
    for values in reader:
        if not values:
            continue
        line = reader.line_num
        try:
            if len(values) != len(headers):
                raise ValueError("Wrong number of columns.")
            row = {key: inventory._text(value, key, key not in ("name", "phone", "location"))
                   for key, value in zip(headers, values)}
            try:
                day = date.fromisoformat(row["date"]).isoformat()
            except ValueError:
                raise ValueError("Use a valid YYYY-MM-DD date.") from None
            if not row["quantity"].isascii() or not row["quantity"].isdigit():
                raise ValueError("Use a positive whole quantity.")
            qty = inventory._integer(int(row["quantity"]), "quantity", 1)
            price = inventory._pence(row["price"], 0.01)
            paid = inventory._pence(row["paid"], 0)
            header = (day, row["customer_code"], row["name"], row["phone"], row["location"], paid)
            bill = bills.setdefault(row["invoice"], {"header": header, "lines": [], "line": line})
            if header != bill["header"]:
                raise ValueError("Customer, date and invoice payment must agree across lines.")
            bill["lines"].append((row["product"], qty, price))
        except ValueError as error:
            errors.append(f"Line {line}: {error}")
    for bill in bills.values():
        if bill["header"][-1] > sum(q * p for _, q, p in bill["lines"]):
            errors.append(f"Line {bill['line']}: payment exceeds the bill total.")
    if not bills and not errors:
        errors.append("No data rows found.")
    return bills, errors


def process(engine, token, data: bytes, *, commit=False) -> dict:
    """Revalidate on confirmation, reject conflicts and skip identical invoice groups."""
    auth.require(engine, token, "Sales entry")
    try:
        bills, errors = _parse(data)
    except (csv.Error, UnicodeError, ValueError) as exc:
        msg = str(exc) if type(exc) is ValueError else "Use a well-formed UTF-8 CSV file."
        return {"errors": [msg]}
    pending = []
    with sales.access(engine, token, write=commit) as (conn, actor):
        run = conn.exec_driver_sql
        for number, bill in bills.items():
            digest = sales.fingerprint([bill["header"], sorted(bill["lines"])])
            known = run("SELECT fingerprint FROM csv_invoices WHERE number=?", (number,)).first()
            if not known:
                pending.append((number, bill, digest))
            elif known.fingerprint != digest:
                errors.append(f"Line {bill['line']}: invoice conflicts with saved history.")
        result = dict(errors=errors, invoices=len(bills), new=len(pending),
                      lines=sum(len(b["lines"]) for b in bills.values()))
        if errors:
            return result
        if actor.role == "Admin":
            result["preview"] = [
                {"Invoice": n, "Date": b["header"][0], "Lines": len(b["lines"]),
                 "Total (£)": sum(q*p for _, q, p in b["lines"]) / 100}
                for n, b in list(bills.items())[:10]
            ]
        if commit and pending:
            for number, bill, digest in pending:
                run("""
                    INSERT INTO csv_invoices(number,issued_on,customer_code,name,phone,location,
                                             paid_pence,fingerprint,user_id)
                    VALUES (?,?,?,?,?,?,?,?,?)
                """, (number, *bill["header"], digest, actor.id))
                run("INSERT INTO csv_items(invoice,line,product,quantity,unit_pence) VALUES (?,?,?,?,?)",
                    [(number, i, *row) for i, row in enumerate(bill["lines"], 1)])
            auth._event(conn, "csv_imported", actor.id, f"invoices={len(pending)}")
        return result
