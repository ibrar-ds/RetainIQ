-- Pair the nth occurrence of an exact line only with the nth in the other sheet.
CREATE TEMP TABLE lines AS
WITH numbered AS (
    SELECT *, row_number() OVER (
        PARTITION BY sheet, invoice, stock_code, description, qty_text, date_text,
                     price_text, customer_id, country ORDER BY source_row
    ) AS occurrence FROM raw
), paired AS (
    SELECT *, min(sheet) OVER (
        PARTITION BY invoice, stock_code, description, qty_text, date_text,
                     price_text, customer_id, country, occurrence
    ) < sheet AS overlap_copy FROM numbered
), typed AS (
    SELECT *, try_cast(date_text AS TIMESTAMP) AS invoice_date,
        CASE WHEN regexp_full_match(qty_text, '[+-]?[0-9]+')
             THEN try_cast(qty_text AS BIGINT) END AS quantity,
        try_cast(price_text AS DECIMAL(20,8)) AS price,
        coalesce(starts_with(upper(invoice), 'C'), false) AS cancellation,
        coalesce(trim(customer_id), '') <> '' AS identified
    FROM paired
), classified AS (
    SELECT *, quantity * price AS amount,
        CASE WHEN overlap_copy THEN 'overlap'
             WHEN invoice_date IS NULL THEN 'invalid_date'
             WHEN coalesce(trim(invoice),'')='' OR coalesce(trim(stock_code),'')=''
                 THEN 'missing_code'
             WHEN quantity IS NULL OR quantity=0 THEN 'invalid_quantity'
             WHEN price IS NULL OR price<=0 THEN 'invalid_price'
             WHEN cancellation AND quantity>0 THEN 'cancel_review'
             WHEN quantity<0 THEN 'refund'
             ELSE 'sale' END AS disposition
    FROM typed
)
SELECT *, cast(round(amount * 100, 0) AS BIGINT) AS amount_pence,
       identified AND disposition='sale' AS churn_purchase,
       disposition IN ('sale','refund') AS included,
       abs(quantity)>=1000 OR abs(price)>=1000 AS outlier
FROM classified;

-- Illustrative scenario only. Never join these columns into historical sales.
CREATE TEMP TABLE demo AS
WITH recent AS (
    SELECT stock_code, sum(quantity) / 90.0 AS daily_units, median(price) AS median_price
    FROM lines
    WHERE disposition='sale'
      AND cast(invoice_date AS DATE) BETWEEN DATE '2011-09-11' AND DATE '2011-12-09'
      AND regexp_full_match(stock_code, '[0-9]{5}[A-Za-z]*')
    GROUP BY stock_code
)
SELECT stock_code, ceil(daily_units * 14)::BIGINT AS stock_quantity,
       round(median_price * 0.70, 2)::DECIMAL(20,2) AS cost_price,
       true AS is_simulated, DATE '2011-12-09' AS as_of_date
FROM recent;
