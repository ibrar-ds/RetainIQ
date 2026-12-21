ALTER TABLE payments ADD COLUMN request_id TEXT;
CREATE UNIQUE INDEX settlement_request ON payments(request_id) WHERE request_id IS NOT NULL;
CREATE TABLE csv_blocks (
    code TEXT PRIMARY KEY,
    reason TEXT NOT NULL CHECK(trim(reason)<>'')
) STRICT;
CREATE INDEX csv_customer_date ON csv_invoices(customer_code,issued_on,number);

CREATE VIEW ledger_customers AS
SELECT source, code, name, phone, email, location, blocked, block_reason FROM customers
UNION ALL
SELECT 'csv', c.customer_code, nullif(c.name,''), nullif(c.phone,''), NULL,
       nullif(c.location,''), b.code IS NOT NULL, b.reason
FROM csv_invoices c LEFT JOIN csv_blocks b ON b.code=c.customer_code
WHERE c.number=(SELECT number FROM csv_invoices x WHERE x.customer_code=c.customer_code
                ORDER BY x.issued_on DESC,x.number DESC LIMIT 1);

CREATE VIEW visible_bills AS
SELECT i.source,i.number,i.issued_at,i.country,c.code,c.name,
       (SELECT sum(amount_pence) FROM items WHERE invoice_id=i.id) AS total,
       CASE WHEN i.source='live' THEN
           (SELECT coalesce(sum(amount_pence),0) FROM payments WHERE invoice_id=i.id)
       END AS paid
FROM invoices i LEFT JOIN customers c ON c.id=i.customer_id
WHERE coalesce(c.blocked,0)=0
UNION ALL
SELECT 'csv',i.number,i.issued_on,NULL,i.customer_code,nullif(i.name,''),
       (SELECT sum(quantity*unit_pence) FROM csv_items WHERE invoice=i.number),i.paid_pence
FROM csv_invoices i WHERE NOT EXISTS (SELECT 1 FROM csv_blocks WHERE code=i.customer_code);
