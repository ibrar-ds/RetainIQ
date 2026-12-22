# Reports

Sign in as Admin and open Reports. Select the report and source. Dates include both endpoints. Leave the exact code blank to include all eligible codes. The page shows up to 20 rows. Each download checks the session again and reads all current matching rows. Records may change between preview and download. Empty previews offer no download buttons.

| Report | Rows and filters |
| --- | --- |
| Sales | One row per bill date with signed units and GBP sales, including refunds and anonymous totals. Blocked transactions contribute without identifiers. |
| Customer ledger | One row per identified, unblocked bill. Filter by issue date and optional customer code. Paid and due are current amounts, including later settlements. |
| Unpaid bills | Same bill filters, including partial payments with a positive outstanding balance. Workbook payment history is unknown and cannot establish unpaid bills. |
| Inventory | All recorded products, including inactive items. Optional product code. Current values only. Unavailable costs and stock stay blank. Simulated values are excluded. |
| Churn | Latest saved scores for unblocked customers. Filter by cutoff and optional customer code. CSV probabilities range from 0 to 1. Excel displays percentages. |
| Forecast | Latest saved estimates by target date. Revenue in GBP and total units have separate rows. Product code selects only that product's units. Avoid summing total units with product estimates. |

Overview cards cover all matching records, including those beyond the preview. Open the breakdown to see percentages based on known values. The inventory count for out-of-stock items includes only recorded zeros. The forecast overview shows shop totals unless you enter an exact product code, in which case it shows that product's estimated units.

Workbook and Live shop are separate. CSV history supports daily sales and both bill reports. Prediction reports include model version and stale status. Refresh stale estimates before making decisions.

## Handling files

Choose Excel for identifiers with leading zeros. CSV is UTF-8 with a byte order mark. Import code and bill columns as text to avoid spreadsheet type guessing. Formula-like text receives a leading apostrophe. Signed numeric amounts stay numeric. Save downloaded files privately. The application does not keep a report archive.

## Manual check

Choose Customer ledger, Workbook and code 14030. Compare the preview with Customers and bills. Download both formats. Verify the same bill numbers and GBP totals, blank payment amounts and Unknown status.
