CREATE TABLE users (
    id INTEGER PRIMARY KEY,
    username TEXT NOT NULL UNIQUE COLLATE NOCASE CHECK(length(trim(username))>0),
    password_hash TEXT NOT NULL CHECK(length(password_hash)>=60),
    role TEXT NOT NULL CHECK(role IN ('Admin','Staff')),
    active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1)),
    session_version INTEGER NOT NULL DEFAULT 0
) STRICT;

CREATE TABLE categories (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE COLLATE NOCASE CHECK(trim(name)<>'')
) STRICT;

CREATE TABLE products (
    id INTEGER PRIMARY KEY,
    source TEXT NOT NULL CHECK(source IN ('live','retail_ii')),
    code TEXT NOT NULL CHECK(trim(code)<>''),
    name TEXT, category_id INTEGER REFERENCES categories(id),
    brand TEXT, barcode TEXT, unit TEXT, shelf TEXT, supplier TEXT, expiry TEXT, notes TEXT,
    currency TEXT NOT NULL DEFAULT 'GBP' CHECK(currency='GBP'),
    selling_pence INTEGER CHECK(selling_pence>=0),
    cost_pence INTEGER CHECK(cost_pence>=0),
    stock INTEGER CHECK(stock>=0),
    reorder_level INTEGER CHECK(reorder_level>=0),
    lead_days INTEGER CHECK(lead_days>=0),
    active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1)),
    CHECK(source='live' OR (stock IS NULL AND cost_pence IS NULL)),
    UNIQUE(source,code), UNIQUE(id,source)
) STRICT;
CREATE INDEX products_category ON products(category_id);

CREATE TABLE customers (
    id INTEGER PRIMARY KEY,
    source TEXT NOT NULL CHECK(source IN ('live','retail_ii')),
    code TEXT NOT NULL CHECK(trim(code)<>''),
    name TEXT, phone TEXT, email TEXT, location TEXT,
    blocked INTEGER NOT NULL DEFAULT 0 CHECK(blocked IN (0,1)),
    block_reason TEXT,
    CHECK(blocked=0 OR length(trim(coalesce(block_reason,'')))>0),
    UNIQUE(source,code), UNIQUE(id,source)
) STRICT;
CREATE INDEX customers_phone ON customers(phone);

CREATE TABLE invoices (
    id INTEGER PRIMARY KEY,
    source TEXT NOT NULL CHECK(source IN ('live','retail_ii')),
    number TEXT NOT NULL CHECK(trim(number)<>''),
    customer_id INTEGER,
    issued_at TEXT NOT NULL CHECK(datetime(issued_at) IS NOT NULL),
    country TEXT, currency TEXT NOT NULL DEFAULT 'GBP' CHECK(currency='GBP'),
    user_id INTEGER REFERENCES users(id),
    FOREIGN KEY(customer_id,source) REFERENCES customers(id,source),
    UNIQUE(source,number), UNIQUE(id,source)
) STRICT;
CREATE INDEX invoices_date ON invoices(issued_at);
CREATE INDEX invoices_customer ON invoices(customer_id,issued_at);

CREATE TABLE items (
    id INTEGER PRIMARY KEY,
    source TEXT NOT NULL CHECK(source IN ('live','retail_ii')),
    invoice_id INTEGER NOT NULL, product_id INTEGER NOT NULL,
    sheet INTEGER, source_row INTEGER,
    sold_at TEXT NOT NULL CHECK(datetime(sold_at) IS NOT NULL),
    description TEXT,
    quantity INTEGER NOT NULL CHECK(quantity<>0),
    unit_millipounds INTEGER NOT NULL CHECK(unit_millipounds>0),
    amount_pence INTEGER NOT NULL CHECK(amount_pence=cast((quantity*unit_millipounds+
        CASE WHEN quantity>0 THEN 5 ELSE -5 END)/10 AS INTEGER)),
    CHECK((source='live' AND sheet IS NULL AND source_row IS NULL AND quantity>0
           AND unit_millipounds%10=0)
       OR (source='retail_ii' AND sheet IS NOT NULL AND sheet IN (1,2)
           AND source_row IS NOT NULL AND source_row>=2)),
    FOREIGN KEY(invoice_id,source) REFERENCES invoices(id,source),
    FOREIGN KEY(product_id,source) REFERENCES products(id,source),
    UNIQUE(sheet,source_row)
) STRICT;
CREATE INDEX items_invoice ON items(invoice_id);
CREATE INDEX items_product ON items(product_id,sold_at);

CREATE TABLE payments (
    id INTEGER PRIMARY KEY,
    invoice_id INTEGER NOT NULL,
    source TEXT NOT NULL DEFAULT 'live' CHECK(source='live'),
    amount_pence INTEGER NOT NULL CHECK(amount_pence>0),
    currency TEXT NOT NULL DEFAULT 'GBP' CHECK(currency='GBP'),
    method TEXT NOT NULL CHECK(trim(method)<>''),
    paid_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    user_id INTEGER REFERENCES users(id),
    FOREIGN KEY(invoice_id,source) REFERENCES invoices(id,source)
) STRICT;
CREATE INDEX payments_invoice ON payments(invoice_id);

CREATE TABLE stock_movements (
    id INTEGER PRIMARY KEY, product_id INTEGER NOT NULL,
    source TEXT NOT NULL DEFAULT 'live' CHECK(source='live'),
    invoice_id INTEGER, user_id INTEGER REFERENCES users(id),
    delta INTEGER NOT NULL CHECK(delta<>0), reason TEXT NOT NULL,
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(product_id,source) REFERENCES products(id,source),
    FOREIGN KEY(invoice_id,source) REFERENCES invoices(id,source)
) STRICT;
CREATE INDEX movements_product ON stock_movements(product_id,recorded_at);

CREATE TABLE model_versions (
    id INTEGER PRIMARY KEY, task TEXT NOT NULL CHECK(task IN ('churn','forecast')),
    version TEXT NOT NULL, metadata_json TEXT NOT NULL DEFAULT '{}' CHECK(json_valid(metadata_json)),
    UNIQUE(task,version)
) STRICT;
CREATE TABLE predictions (
    id INTEGER PRIMARY KEY, customer_id INTEGER NOT NULL REFERENCES customers(id),
    model_id INTEGER NOT NULL REFERENCES model_versions(id), cutoff TEXT NOT NULL,
    probability REAL NOT NULL CHECK(probability BETWEEN 0 AND 1),
    explanation TEXT, exposure_pence INTEGER,
    currency TEXT NOT NULL DEFAULT 'GBP' CHECK(currency='GBP'),
    UNIQUE(customer_id,model_id,cutoff)
) STRICT;
CREATE TABLE forecasts (
    id INTEGER PRIMARY KEY, product_id INTEGER REFERENCES products(id),
    model_id INTEGER NOT NULL REFERENCES model_versions(id),
    cutoff TEXT NOT NULL, target_date TEXT NOT NULL CHECK(target_date>cutoff),
    units REAL CHECK(units>=0), revenue_pence INTEGER,
    currency TEXT NOT NULL DEFAULT 'GBP' CHECK(currency='GBP'),
    CHECK(units IS NOT NULL OR revenue_pence IS NOT NULL)
) STRICT;
CREATE UNIQUE INDEX forecast_identity ON forecasts(model_id,cutoff,target_date,coalesce(product_id,0));
CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT NOT NULL) STRICT;
CREATE TABLE audit_events (
    id INTEGER PRIMARY KEY, user_id INTEGER REFERENCES users(id),
    action TEXT NOT NULL, details TEXT, recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
) STRICT;
CREATE INDEX audit_time ON audit_events(recorded_at);

CREATE VIEW invoice_totals AS
SELECT i.id, i.source, i.currency, coalesce(sum(t.amount_pence),0) AS total_pence
FROM invoices i LEFT JOIN items t ON i.id=t.invoice_id GROUP BY i.id;

CREATE VIEW receivables AS
SELECT i.id, i.customer_id, i.currency,
       (SELECT coalesce(sum(amount_pence),0) FROM items WHERE invoice_id=i.id) -
       (SELECT coalesce(sum(amount_pence),0) FROM payments WHERE invoice_id=i.id) AS balance_pence
FROM invoices i WHERE i.source='live';
