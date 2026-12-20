# Online Retail II data dictionary

The workbook is read-only. The two source partitions in data/processed/retail/source preserve values as text, with typed Excel dates serialized in ISO format. They preserve textual leading zeros. A numeric cell formatted with a display mask does not supply the original text. Sheet 1 is Year 2009-2010 and sheet 2 is Year 2010-2011. Use (sheet, source_row) as a stable key for this workbook version. Rows start at Excel line 2.

| Excel field | Classified Parquet columns | Interpretation |
| --- | --- | --- |
| Invoice | invoice, cancellation | Opaque text. A leading C flags cancellation. |
| StockCode | stock_code | Opaque product or adjustment code, never an inventory count. |
| Description | description | Optional source text. Category is absent and would require a separate mapping. |
| Quantity | qty_text, quantity | Signed integer units on this transaction. Returns may be negative. |
| InvoiceDate | date_text, invoice_date | Local timestamp with no time zone supplied. Invalid timestamps are excluded. |
| Price | price_text, price | Unit selling price in assumed GBP per proposal section 1.5. No currency column exists. Country cannot establish currency. |
| Customer ID | customer_id, identified | Optional text. Blank IDs remain anonymous without a shared substitute ID. |
| Country | country | Source country string. |

## Reconciliation and selection

- lines1.parquet and lines2.parquet keep all source lines, including rejects. Consumers must filter on included for net sales. amount is signed quantity times price using decimal arithmetic. amount_pence is rounded per line to the nearest penny, ties away from zero. Keep source precision through multiplication. Payments and receivables are unknown.
- occurrence numbers equal eight-field lines in original sheet order. Pair the first copy on each sheet, then the second, and so on. Flag only the matched second-sheet rows as overlap_copy. This preserves the larger multiplicity and assumes matched occurrences are duplicated history. Repeated lines inside a sheet alone are insufficient grounds for deletion.
- disposition assigns exactly one reason in priority order. Exclude overlap, invalid_date, missing_code, invalid_quantity (including zero), invalid_price (including zero or negative) and cancel_review (positive quantity on C invoices). Retain remaining negative units as refund and positive units as sale. Refund is an accounting proxy, not proof a payment was returned. Review adjustment and non-product codes before interpreting as merchandise demand.
- churn_purchase requires an identified, included sale. Identified refunds remain available for return features. Never infer names, phone numbers or real customer balances. outlier flags absolute quantity or price of at least 1,000 for review without automatic removal.
- quality.json records nulls, extremes, date ranges, amounts, overlapping diagnostic counts, exclusive dispositions and identified versus anonymous totals. Raw and classified counts and signed amounts must match. Unparseable amounts contribute no monetary value and are counted separately. expected_delta compares input count with 1,067,371. Review any nonzero delta before import.

## Stock quantity and cost price

Real stock requires a dated physical opening count followed by receipts, sales, returns and adjustments. Real cost needs purchase invoices or a supplier cost register. The workbook supplies neither. Unknown values must stay unknown in the live database.

For a reproducible, optional scenario only, demo_inventory.parquet contains stock_code, stock_quantity, cost_price in GBP, is_simulated=true and as_of_date=2011-12-09. The last 90 calendar days include 11 September through 9 December. Only retained positive sales with five-digit codes and optional letter suffixes qualify. This heuristic skips many service codes and can omit genuine products. Missing codes in this file imply no estimate.

- Simulated stock equals 14 days of average units sold, rounded up. Divide units by all 90 days including days with no sales. This models a two-week supply.
- Simulated cost equals 70% of the median observed line unit price over the same period, rounded to pennies. This assumes a 30% gross margin at the median. Neither assumption is calibrated to this retailer.
- Example: 180 units sold over 90 days and a median £10 price produce 28 demo units and £7 demo cost. Keep the scenario separate from historical sales, live stock, real profit reporting and model training. Cost is Admin-only in any future demo UI.
