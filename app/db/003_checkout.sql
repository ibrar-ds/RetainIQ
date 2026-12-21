CREATE TABLE checkouts (
    request_id TEXT PRIMARY KEY,
    invoice_id INTEGER NOT NULL UNIQUE REFERENCES invoices(id),
    fingerprint TEXT NOT NULL,
    method TEXT NOT NULL,
    paid_pence INTEGER NOT NULL CHECK(paid_pence >= 0)
) STRICT;

CREATE TABLE csv_invoices (
    number TEXT PRIMARY KEY,
    issued_on TEXT NOT NULL CHECK(date(issued_on) IS NOT NULL),
    customer_code TEXT NOT NULL,
    name TEXT NOT NULL, phone TEXT NOT NULL, location TEXT NOT NULL,
    paid_pence INTEGER NOT NULL CHECK(paid_pence >= 0),
    currency TEXT NOT NULL DEFAULT 'GBP' CHECK(currency='GBP'),
    fingerprint TEXT NOT NULL,
    user_id INTEGER NOT NULL REFERENCES users(id),
    imported_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
) STRICT;
CREATE INDEX csv_date ON csv_invoices(issued_on);

CREATE TABLE csv_items (
    invoice TEXT NOT NULL REFERENCES csv_invoices(number),
    line INTEGER NOT NULL CHECK(line>0),
    product TEXT NOT NULL,
    quantity INTEGER NOT NULL CHECK(quantity>0),
    unit_pence INTEGER NOT NULL CHECK(unit_pence>0),
    PRIMARY KEY(invoice,line)
) STRICT;
