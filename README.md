# RetainIQ

Local retail dashboard for Windows and Python 3.11. The app supports eleven pages. It checks whether a workbook exists without opening it. Dashboard and Revenue read SQLite directly. The workbook import runs separately from the UI. Sign-in and Staff creation work locally. Inventory and checkout changes are live. Predictions use offline models. Keep the app on localhost.

## Quick start

Run PowerShell from the RetainIQ repository root. Skip environment creation when .venv already exists.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m streamlit run app/main.py
```

Open http://127.0.0.1:8501 or the local port shown in the terminal. Stop with Ctrl+C. The retail dashboard works offline after installation. Email delivery needs a connection. Use the project root so Streamlit loads .streamlit/config.toml.

Create the first Admin on a trusted machine and sign in. Choose **Default** (navy), **White** or **Black** from the appearance menu in the top-right toolbar. Each preview shows its sidebar and workspace. The browser remembers this choice when local storage is available. Restart Streamlit after changing the theme configuration file.

## Try a synthetic sale history

Use a separate demo checkout with a new database. No workbook, trained model or email account is needed. Generate the sample in a second PowerShell window from the same root.

```powershell
.\.venv\Scripts\python.exe -m app.demo
```

1. In **Sales entry → Historical CSV**, upload `data/demo_sales.csv`. Check two invoices and three lines. Select **Confirm import** once. This saves history in the demo database.
2. Open **Dashboard**, select **CSV history**, set **App date** to 10 May 2024 and choose **Today**. Expect £23.00 net sales, two orders and two new customers.
3. In **Customers and bills** choose the same source and find DEMO-1 under **All bills**. Two pens and one book total £15.00. The £5 payment applies once. Uploading the sample again adds no invoices.

See the [fresh clone and five-minute demo](docs/HANDOVER.md), [operator guide, architecture and ERD](docs/GUIDE.md) and [evaluation and viva practice](docs/EVALUATION.md).

## Local configuration

No workbook is required. To use a local path, copy .env.example to .env if absent and set RETAINIQ_WORKBOOK. Use forward slashes. Relative paths resolve from the repository root. The process environment overrides .env. Keep the workbook and .env private. File presence does not indicate validated data.

## Development

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m pytest -q
```

Streamlit AppTest checks the dashboard and page transitions offline. The full install includes Streamlit 1.68.0, SQLAlchemy 2.0.44, Plotly 6.5.0, DuckDB 1.4.4, scikit-learn 1.8.0, XGBoost 3.2.0, Prophet 1.3.0 and pytest 9.2.0. Exact direct pins are in [runtime](requirements.txt), [data](requirements-data.txt), [models](requirements-ml.txt) and [development](requirements-dev.txt). GitHub Actions runs the synthetic suite on Windows with Python 3.11. See the [roadmap](docs/ROADMAP.md) and [acceptance plan](docs/TRACEABILITY.md).

## Offline workbook analysis

Install requirements-dev.txt as above or just requirements-data.txt for the three standalone commands below. Run from the repository root. For this optional example place your local workbook at `data/raw/online_retail_II.xlsx`. Skip the environment override if you already configured a different path in `.env`.

```powershell
$env:RETAINIQ_WORKBOOK = (Resolve-Path '.\data\raw\online_retail_II.xlsx').Path
.\.venv\Scripts\python.exe -m app.analytics.workbook
.\.venv\Scripts\python.exe -m app.analytics.audit
.\.venv\Scripts\python.exe -m app.analytics.charts
```

Run each command only after the previous command succeeds. Extraction refreshes both cached sheets. Audit refreshes classified partitions, quality.json and the isolated demo_inventory.parquet. Open data/processed/retail/sales.html locally or use notebooks/01_eda_cleaning.ipynb in a Python notebook environment with the data dependencies installed. No database or live stock is changed. Keep data outputs private and clear notebook outputs before staging. See the [field definitions and simulation rules](docs/DATA_DICTIONARY.md).

## Local SQLite history

Use the Python 3.11 environment with requirements-dev.txt installed. Complete the workbook analysis first. Run from the project root with other writers stopped.

```powershell
.\.venv\Scripts\python.exe -m app.db.import_history
```

The command migrates data/retainiq.sqlite3 and imports included lines from the two Parquet partitions from the workbook analysis. A second run of the same snapshot should report zero added lines. The Inventory page uses live products only. Keep the SQLite file and any journals private.

### Database rules

- Use app.db.database.engine_for and migrate before first use. SQLite 3.38+ with JSON support is required. Migrations use PRAGMA user_version in a transaction. Append numbered files to MIGRATIONS, using one complete SQL statement per line or multiline block. Back up existing data before schema changes.
- The importer reads 10,000 lines per batch into a temporary table under one write transaction. It checks source identity, item amounts, foreign keys, per-invoice sums and overall totals before commit. Any exception rolls back the import. Reordered, removed or changed source lines require review and a separately rebuilt database.
- A historical line is identified by the original sheet and Excel row in this fixed workbook. Invoice numbers are unique within each source. Different times within a bill are preserved on items. The earliest timestamp dates the invoice. Reject mixed dates, countries or customers within an invoice.
- Prices in the source can include fractional pence. Store historical unit prices as integer thousandths of GBP and round signed line amounts to integer pence. Live prices use whole pence. Invoice currency is GBP. invoice_totals sums the signed items.
- Historical customer and product codes occupy a separate namespace. Each product uses a representative source description, with actual descriptions retained per line. Anonymous invoices have no customer link. Historical payments, stock, costs and receivables are unknown. The receivables view, payments and movements are live-only. The optional demo inventory file is never imported.

## Local access

Keep Streamlit bound to 127.0.0.1. On a trusted single-user computer, launch the app and complete **Create first Admin** before giving anyone access. Whoever completes the empty-database form first becomes Admin. The form disappears once any account exists. There are no default credentials. Choose a username with 3–40 ASCII letters, digits, underscores, dots or hyphens and a unique password of at least 12 characters (maximum 72 UTF-8 bytes).

Sign in and open **Users and settings** to create a Staff account. Use **Sign out** before switching accounts. Staff see Dashboard quantities, Inventory, Sales entry, Forecast quantities, Inventory insights and Help Center. Admins can access all eleven pages. Role, password and activation changes end the affected sessions.

Each session has an eight-hour maximum lifetime. Logout revokes that session. Changing role, active status, password hash or session version revokes all sessions for that account. Permissions are checked on reruns and protected service calls. Only the database pool is shared between sessions. SQLite holds bcrypt hashes and session token digests. Keep the local database private and restrict OS access to the project. Direct database access bypasses the application roles.

## Live inventory

Open Inventory and expand Add item. Use a unique item code, name, category and unit. Enter the GBP selling price, a physical opening count, reorder level and lead time in days. Supplier and contact share a text field. Cost is optional and accessible only to Admin. Staff edits preserve existing cost. Keep sensitive cost details out of shared notes.

Both roles can search by code, name or barcode, filter by category and status, and select an item to edit, adjust or deactivate. Zero units are Critical. Positive quantities up to and including the reorder level are Low. Higher quantities are Normal. Deactivation removes the item from active counts and preserves history and its code.

Use Adjust stock for signed changes and explain each change. The balance, movement and audit event commit together. The running balance must match the sum of deltas. Zero opening stock requires no movement. Stock history timestamps are UTC. Historical items and simulated estimates never populate live stock.

## Sales entry

Admin and Staff can open Checkout. First add an active product with stock in Inventory. Use an exact live customer code, phone or name. Resolve ambiguous matches by code. Only code and name are returned. For a new customer, enter a unique code, full name, phone and location. Email is optional. Historical workbook IDs are separate.

Select products, set units, choose the method and enter GBP paid. The default is zero. Review the outstanding balance before saving. Saving writes a real invoice, price snapshots, any payment, stock movements and audit events together. Zero paid leaves the entire amount due. Overpayment is rejected. Retry protection applies to the same submission key. New bill starts a distinct sale. No payment gateway is contacted.

### Historical CSV

Select Historical CSV and download the header template. Use UTF-8 up to 5 MB. Keep invoice numbers, customer codes and product codes as text. Include invoice, date (YYYY-MM-DD), customer_code, name, phone, location, product, quantity, price and paid. The three contact fields may be empty. Use positive whole units and positive GBP prices. Repeat invoice details and the same nonnegative invoice-level payment on each line. Repeated item lines count separately.

Staff can review counts and errors. Admin can also preview the first ten invoice summaries. Correct every error before confirming. The same invoice number and content are skipped on retry even when row order changes. Conflicting versions stop the entire upload. Only import distinct historical invoices. Matching across workbook, CSV and live sources is not automatic. CSV records are isolated in csv_invoices and csv_items and do not change live inventory or receivables.

## Customers and bills

Sign in as Admin and select a source. Live shop, Workbook and CSV history are separate namespaces. Identical codes across sources do not imply the same customer. Search by code, name or phone in Customer ledger. Missing workbook names display as Customer-14030, for example, and contact details remain unknown. Invoice countries are shown separately from the customer address.

Top customers ranks the five highest positive net purchase amounts, including refunds. This month and This year run through the selected day. Last month covers the complete previous calendar month. All time includes history up to the selected day. Workbook defaults to 9 December 2011. Live and CSV default to the local calendar date. Anonymous invoices appear in All bills but have no account or ranking.

Use All bills to filter by invoice number and status. Select a bill to inspect sale-time line prices. Only live invoices accept additional payments. Enter the amount and method, then select Record payment. Repeated submission of the same payment request is idempotent. A new submission is a new payment. Excess payments and stale balances are rejected. Historical CSV paid amounts are snapshots. Workbook payments and balances display as Unknown.

Block or unblock with a required reason. Blocked accounts appear only under Blocked. Blocking prevents new checkout against that live account and hides the account from the ledger and rankings. Unblocking restores access to the preserved history. No records are deleted.

## Dashboard and Revenue

Select Workbook, Live shop or CSV history. Workbook opens on 9 December 2011 with Month selected. Change App date for a different cutoff. Live and CSV default to the current UTC day. Each rerun reads a fresh transaction snapshot. No user-specific analytics results are cached. Refresh the page to see writes from another session.

- Today compares by hour, Week runs from Monday, Month compares by day and Year compares by month. CSV dates have no times, so Today shows one daily point. Comparisons use the same elapsed portion of the preceding calendar period. A complete month compares with the entire previous month. Percent change divides the difference by the absolute prior amount. Zero or undefined baselines display no percentage.
- Signed unit counts and net sales include refunds. Orders count distinct invoices containing a positive line. Average order value divides net sales by orders and rounds to pence. A new customer counts on the first positive invoice within that source, excluding anonymous buyers. Anonymous and blocked transactions remain in aggregate figures without customer identities.
- Category filters include only matching lines. A mixed invoice counts once per matching selection. New customers still use their first invoice across all categories. Workbook category labels are approximate keyword matches against representative product descriptions. Unmatched descriptions are Unclassified. Live categories come from Inventory. CSV has no category field.
- Receipts sum payments by payment date. Open balances cover all live bills through the selected end date less payments through that date. These figures require Live shop with all categories because payments belong to invoices. Stock alerts show current active live inventory independent of historical dates.
- Staff receive quantities, best sellers by units and current live stock alerts. Financial comparisons and the Revenue page require Admin. Bar compares periods side by side. Line and Area show trends. Running total shows cumulative values for additive metrics across multiple time slots. With Compare periods enabled and activity in both periods, the change chart shows differences between matching slots. The dashboard ranks up to five best sellers by net units. Future forecasts and churn scoring are separate modules.

## Churn features

With the workbook partitions available, run from the project root in PowerShell.

~~~powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-ml.txt
.\.venv\Scripts\python.exe -m app.ml.build_features --horizon 90
~~~

Run [Notebook 02](notebooks/02_churn_features.ipynb) with the same environment and horizon. Check for four validation folds and the reserved 2011-09-09 cutoff on the original data. Keep data/processed/churn and notebook outputs private. See [feature definitions and counts](docs/CHURN_FEATURES.md).

## Churn training

See [training commands and historical results](docs/CHURN_TRAINING.md). Open [Notebook 03](notebooks/03_train_churn.ipynb) to inspect the local evaluation report without refitting the model.

## Churn risk

As Admin, open Churn risk, select Workbook and press Refresh scores. See [the review guide](docs/CHURN_RISK.md) for prerequisites, interpretation and stale scores.

## Forecasts

See [forecast training, backtests and refresh instructions](docs/FORECAST.md). Review the latest report in [Notebook 04](notebooks/04_forecast.ipynb). Admin publishes predictions on Forecast with Refresh Predictions.

## Inventory insights

Open Inventory insights for stock cover, reorder suggestions, fast movers and inactive stock. The Workbook simulation is optional. See [units, assumptions and limitations](docs/INVENTORY_INSIGHTS.md).

## Reports

Admin can preview and download six reports in Excel or CSV. See [report filters and file handling](docs/REPORTS.md).

## Toolbar

After sign-in, use the bell for live stock alerts, the history icon for recent activity and the gear for personal dashboard defaults. See the [toolbar guide](docs/GUIDE.md#toolbar) for role visibility and alert rules.

## Users and settings

An Admin can create a Staff account, promote it to Admin, reset passwords and disable access. Keep at least one active Admin. Review audit history in Activity. Preferences persist in SQLite. The low-stock limit and supplier lead time prefill new products and preserve existing product overrides.

The workbook app date controls historical analysis defaults and prediction cutoffs. Live shop records keep their actual dates. Changing the churn horizon requires a compatible trained logistic model for that horizon. Short histories may prevent training. A stale estimate keeps its original prediction window. Rebuild workbook forecasts after changing the date.

Use Backup to download a consistent SQLite snapshot. Keep this unencrypted file private. See [backup and restore](docs/RESTORE.md) before switching databases.

## Help Center

Both roles have access to the guide, FAQ, About us and Contact. Messages are stored locally and appear under Users and settings in the Admin inbox. Optional Gmail notifications use the same account for sending and receiving. Set RETAINIQ_CONTACT_GMAIL and RETAINIQ_GMAIL_APP_PASSWORD in the private project .env file. Use a Google App Password and keep it out of Git. Without credentials the form saves locally. A failed email leaves the local message intact. Only new submissions trigger notifications.

## Integration checks

Dashboard shortcuts carry the selected Workbook or Live shop source to the requested page. Use Tab and Enter for navigation. See [integration checks and page timings](docs/INTEGRATION.md) for the isolated shop workflow, Chrome checks and manual review list.
