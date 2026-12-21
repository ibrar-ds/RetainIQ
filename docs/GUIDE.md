# RetainIQ operator guide

Start with the [PowerShell setup and demo](../README.md#quick-start) in a clean folder. Keep the terminal open. If the port is busy, use the URL printed by Streamlit. An empty installation should ask for the first Admin. If it shows an existing login, check the project directory before entering data.

## Five-minute demonstration

1. Open the theme button at the top right to preview Default, White and Black. Select a theme or press Escape to dismiss the menu. The RetainIQ trend arrow appears above the navigation. Sign in as Admin. Run the [two-invoice exercise](../README.md#try-a-synthetic-sale-history). Show how changing the source or date changes the totals.
2. In the demo database, create a live product with code DEMOPEN, price £3.50, cost £2 and five opening units. Enter a category, unit and supplier lead time. Sell two units through Checkout to a fictional buyer. Collect £5 and save once. Show the £7 receipt, three remaining units and £2 balance. Record the remaining £2 in Customers and bills and verify the balance. The CSV figures stay unchanged.
3. Review the live revenue and inventory movement. Explain why the short demo history cannot substantiate a 30-day forecast. Use the [evaluation summary](EVALUATION.md) for historical evidence.
4. Create a Staff account in Users and settings. Sign out, then sign in as Staff. Demonstrate the reduced menu and restricted fields. Sign out again. Keep the demo database separate from a real shop.

## Toolbar

After signing in, use the three icons beside Theme. Open a panel to refresh its contents. Press Escape to close it.

- **Alerts** lists up to eight active Live shop products, empty stock first. The amber dot indicates a current stock issue. Low stock means a positive quantity at or below the item's reorder level. Open Inventory for the full list. These alerts are independent of the selected dashboard source and date.
- **Recent activity** shows the latest ten recorded events in UTC. Admin sees activity across the shop. Staff see only events linked to their own account. Detailed audit records remain under Users and settings for Admin.
- **Quick settings** saves your default Dashboard and Revenue period, chart and comparison preference. You can also mute low-stock alerts. Empty-stock warnings stay enabled. Your choices are tied to your account. Admin can open Users and shop settings for shared defaults and backups.

## Daily tasks

| Page | What to check |
| --- | --- |
| Dashboard | Choose the source, app date and period first. Inspect matching categories and the prior period. |
| Inventory | Search by code before adding an item. Record stock changes with reasons. Verify the movement and count. |
| Sales entry | Check product quantities and tender before saving. Use Historical CSV for prior invoices. |
| Revenue | Compare net sales to receipts. An invoice and its later payment can belong to different periods. |
| Customers and bills | Choose the source before searching by code. Inspect bill lines before collecting a live balance. Review Blocked separately. |
| Churn risk | Check the model date, horizon and risk band. Review individual drivers before acting. |
| Forecast | Check publication date and source. Rebuild stale estimates offline. Staff can review unit trends. |
| Inventory insights | Check supplier lead time and stock cover. Treat simulated workbook quantities as illustrative. |
| Reports | Preview filters before exporting. Keep downloads private. |
| Users and settings | Review account access, audit events and the inbox. Keep an active Admin and a private [backup](RESTORE.md). |
| Help Center | Read the FAQ or submit a message. Check the local inbox if notification delivery fails. |

Staff can access Dashboard, Inventory, Sales entry, Forecast, Inventory insights and Help Center. Admin has all eleven pages. Use Tab and Enter for the navigation buttons. On compact screens expand the sidebar to change pages. Press Tab to reveal the skip link for direct access to page content. Default uses navy surfaces. White and Black offer brighter and darker backgrounds.

## Architecture

Streamlit starts in `app/main.py`. Components render role-specific controls. Services validate the session, permissions and business rules before reading or writing SQLite through SQLAlchemy. A live checkout commits its bill, items, payment when present and stock changes together. A CSV import uses a separate ledger. Workbook extraction and training run outside the web process.

```mermaid
flowchart LR
    Browser --> Streamlit --> Services --> SQLite
    CSV --> Services
    Workbook --> Audit --> Partitions --> Import --> SQLite
    Partitions --> ChurnTraining --> Models
    SQLite --> ForecastTraining --> Models
    Models --> Refresh --> SQLite
    Services --> Refresh
    Services -. optional notification .-> Gmail
```

## Entity relationships

The diagram follows the [SQL migrations](../app/db). Optional links allow anonymous transactions, automated events and aggregate forecasts. Source-aware foreign keys keep workbook and live lines aligned with their headers.

```mermaid
erDiagram
    users ||--o{ sessions : owns
    users |o--o{ audit_events : acts
    users ||--o{ contact_messages : sends
    users |o--o{ invoices : issues
    users |o--o{ payments : receives
    users |o--o{ stock_movements : records
    categories |o--o{ products : groups
    customers |o--o{ invoices : buys
    invoices ||--o{ items : contains
    products ||--o{ items : supplies
    invoices ||--o{ payments : settles
    invoices ||--o| checkouts : identifies
    products ||--o{ stock_movements : tracks
    invoices |o--o{ stock_movements : causes
    users ||--o{ csv_invoices : imports
    csv_invoices ||--o{ csv_items : contains
    customers ||--o{ predictions : receives
    model_versions ||--o{ predictions : scores
    model_versions ||--o{ forecasts : generates
    products |o--o{ forecasts : targets
    settings {
        TEXT key PK
        TEXT value
    }
    csv_blocks {
        TEXT code PK
        TEXT reason
    }
```

Settings store key-value preferences. CSV blocks apply by customer code. CSV history has its own invoice identifiers and payment snapshots.

## Optional model reproduction

Use a licensed local workbook in the expected two-sheet format. Configure the local path as described in [local configuration](../README.md#local-configuration). Stop other writers and back up any existing database. Run from the repository root in the full development environment. Check each exit code and inspect the audit before continuing.

```powershell
.\.venv\Scripts\python.exe -m app.analytics.workbook
.\.venv\Scripts\python.exe -m app.analytics.audit
.\.venv\Scripts\python.exe -m app.analytics.charts
.\.venv\Scripts\python.exe -m app.db.import_history
.\.venv\Scripts\python.exe -m app.ml.build_features --horizon 90
.\.venv\Scripts\python.exe -m app.ml.train_churn --horizon 90
.\.venv\Scripts\python.exe -m app.ml.train_forecast --source retail_ii
```

Check the [audit definitions](DATA_DICTIONARY.md), [feature cutoffs](CHURN_FEATURES.md), [training report](CHURN_TRAINING.md) and [forecast backtests](FORECAST.md). As Admin select Workbook and the matching app date. Use Refresh scores on Churn risk and Refresh Predictions on Forecast. Check versions and stale warnings. A different dataset or cutoff can change eligibility and scores. Keep all outputs local. Load only trusted artifacts.
