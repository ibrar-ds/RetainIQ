# RetainIQ progress

Fresh project confirmed by user. Keep D:\RetainIQ-FYP open. Edit only RetainIQ.
NEXT runs only the first unfinished numbered prompt in Codex-Prompts. In a new chat use EXTRA-Resume-New-Chat.txt first. Publishing requires separate approval.

Numbered roadmap completed through Step 22. The redesigned app was published and verified at a49219f.

## GitHub connection before Step 03

- Use the existing https://github.com/ibrar-ds/RetainIQ.git only. After successful module tests prepare a reviewed local commit and ask before each push. Never force push or overwrite work.
- Updated .gitignore, AGENTS.md, docs/ROADMAP.md and this tracker. git check-ignore --no-index passed 35 exclusion and nine inclusion cases. The child interpreter confirmed isolated Python 3.11. Verified local push.default simple and pull.ff only.
- GitHub CLI verified ibrar-ds and the private, empty ibrar-ds/RetainIQ repository. git ls-remote --symref returned no refs. Added origin, verified fetch and push URLs with git remote -v and ran git fetch origin successfully. Configured a repository-local GitHub no-reply author. Windows Git status works for this child. The first approved push published 741507b.

| Step | Task | Build | Test |
| --- | --- | --- | --- |
| 00 | Start D Drive | Done | Passed |
| 01 | Git and Virtual Environment | Done | Passed |
| 02 | Proposal and Plan | Done | Passed |
| 03 | App Foundation | Done | Passed |
| 04 | Workbook and EDA | Done | Passed |
| 05 | Database and Import | Done | Passed |
| 06 | Login and Roles | Done | Passed |
| 07 | Inventory | Done | Passed |
| 08 | Checkout and CSV | Done | Passed |
| 09 | Customer Ledger | Done | Passed |
| 10 | Dashboard and Revenue | Done | Passed |
| 11 | Churn Features | Done | Passed |
| 12 | Train Churn | Done | Passed |
| 13 | SHAP and Churn Page | Done | Passed |
| 14 | Forecast | Done | Passed |
| 15 | Inventory Insights | Done | Passed |
| 16 | Reports | Done | Passed |
| 17 | Settings Backup Help | Done | Passed |
| 18 | Integration and UI | Done | Automated checks passed |
| 19 | Documentation and Viva | Done | Setup and synthetic demo verified |
| 20 | GitHub Repository | Done | Remote verified |
| 21 | Review Commit Push | Done | Published app verified |
| 22 | Fresh Clone and Handover | Done | 87 tests passed |

## 01 Git and Virtual Environment

Ran these commands from D:\RetainIQ-FYP\RetainIQ after confirming no existing repository or environment. The sandbox launcher listed no interpreters, so the installed Python 3.11 executable created the environment directly.

```powershell
git init -b main
git rev-parse --show-toplevel
git remote
git config --local --name-only --list
& "$env:LOCALAPPDATA\Programs\Python\Python311\python.exe" -m venv .venv
.\.venv\Scripts\python.exe -m pip --version
git status -sb -uall
git check-ignore -- .env .venv/Scripts/python.exe data/raw/a.csv a.db-wal
git check-ignore -- .env.example
```

- Created .git and .venv in the child only. Added .gitignore and .vscode/settings.json and updated PROGRESS.md. No remote, staging or commits. Confirm local author name and email before committing.
- Python assertions verified 3.11.9, sys.prefix != sys.base_prefix, the resolved D drive environment and the configured executable. pip 24.0 runs inside .venv. All 18 private/generated sample paths were ignored. The placeholder .env.example stays visible. Get-FileHash showed unchanged global Git and VS Code settings.
- Keep the parent open. The child setting applies when RetainIQ is a workspace folder. From the parent, use Ctrl+Shift+P, Python: Select Interpreter, Enter interpreter path and choose D:\RetainIQ-FYP\RetainIQ\.venv\Scripts\python.exe. The live editor selection has not been verified.
- Optional activation from the child is `.\.venv\Scripts\Activate.ps1`. If scripts are restricted, run `.\.venv\Scripts\python.exe --version` directly. Use that executable with -m pip for installs.
- Viva question: Why isolate dependencies? Each project can use compatible package versions without changing other projects.
- Suggested commit message: `chore: configure local Python environment and Git exclusions`

## 00 Start D Drive

- Get-Location and Get-ChildItem -Force confirmed D:\RetainIQ-FYP with Final Year Project and Codex-Prompts. All 23 numbered titles read.
- Get-ChildItem 'Final Year Project','Final Year Project\Data Set','Final Year Project\Diagrams Images' -File found the final proposal PDF, README.md, File structer.txt, HTML prototype, UX Design .PNG, eight diagram files and Data Set\online_retail_II.xlsx. Python zipfile testzip() passed on the workbook. Data validation follows in 04.
- New-Item -ItemType Directory -Path .\RetainIQ succeeded. Only RetainIQ/PROGRESS.md created. Python shutil.disk_usage reported 310.5 GiB free.
- git rev-parse --show-toplevel and git -C RetainIQ status --short both reported no repository, as expected. No remote operations or Git initialization.
- Get-Command git,gh,py,python and git --version found Git 2.56.1.windows.2, py and Python 3.12.10 (64-bit) at the user-local Python312 installation. py -0p listed no interpreters. gh unavailable on PATH.
- No prior tests. No Step 00 blockers.

## Prerequisites verified after Step 00

Windows winget installed Python.Python.3.11 and GitHub.cli. In the Windows user session, py -0p listed both versions, py -3.11 loaded venv and ensurepip on 3.11.9, py -3.11 -m pip --version returned 24.0, and python --version remained 3.12.10. After refreshing PATH, gh --version returned 2.108.0. Authentication is pending. In Step 01 use py -3.11 -m venv .venv inside RetainIQ. If the sandbox launcher cannot see registered versions, use the Python311 executable under the user's LocalAppData\Programs\Python directory.

## 02 Proposal and Plan

- Added AGENTS.md, docs/TRACEABILITY.md, docs/DECISIONS.md and docs/ROADMAP.md. Updated this tracker. All requested references were accessible. Reviewed the PDF using pdftotext -enc UTF-8, DOCX and viva text via zipfile and ElementTree, README, tree and prototype via Get-Content, and diagrams and UX via scaled previews.
- Ran inline assertions through .\.venv\Scripts\python.exe - comparing pdftotext output with all 19 ID and printed page pairs, seven quality attributes, eleven HTML navigation labels and 23 numbered prompt files. All matched. Python 3.11 isolation, git rev-parse --show-toplevel, git status -sb -uall and git check-ignore .env .venv/Scripts/python.exe data/raw/test.csv passed.
- Passed means documentation coverage only. Application tests, model evaluation and usability trials remain pending. Review proposed Staff CSV permissions, ABC restrictions, stock thresholds and timing target before release. No inaccessible inputs. No commit or publication.
- Manual check: compare FR-06 and FR-14 with Sales entry and Customers and bills in docs/DECISIONS.md.
- Viva question: Why separate checkout from the ledger? A cashier needs the current payment to finish a sale while historical debts and account controls require Admin access.
- Suggested commit message: docs: map proposal requirements to acceptance checks and implementation steps

## 03 App Foundation

- Added app/main.py, app/config.py, app/components/shell.py, app/services/workspace.py and package initializers for app, components, services, db, ml and utils. Added .env.example, .streamlit/config.toml, README.md, requirements.txt, requirements-dev.txt, requirements-ml.txt and tests/test_foundation.py. Updated this tracker.
- Installed Streamlit 1.68.0, python-dotenv 1.2.4 and pytest 9.2.0 in the child environment. No training dependencies added. Installation required Windows network access. Reproduce with .\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt.
- .\.venv\Scripts\python.exe -m pip check passed. .\.venv\Scripts\python.exe -m pytest -q --tb=short -o faulthandler_timeout=45 passed all eight tests in Windows including AppTest navigation through eleven pages, return to Dashboard, missing data, imports and local configuration. Earlier checks passed for 44 ignore cases, 19 requirements, seven attributes, 11 prototype labels and 23 steps.
- Sandbox server startup timed out. In Windows, launched python -m streamlit run app/main.py --server.port 64767 via the child interpreter. GET /_stcore/health returned ok on 127.0.0.1 and the temporary server was stopped.
- Manual check from RetainIQ: .\.venv\Scripts\python.exe -m streamlit run app/main.py. Open the displayed URL, select Inventory and return to Dashboard. Expect empty metrics. Browser visual comparison is pending. Login, imports, live figures and models are future work.
- Viva question: Why use dashes? An unavailable measurement cannot establish zero sales.
- Suggested commit: feat(app): build the offline RetainIQ Streamlit shell

## 04 Workbook and EDA

- Added app/analytics streaming, classification SQL, reconciliation and charts, notebook 01, tests/test_analytics.py, requirements-data.txt and docs/DATA_DICTIONARY.md. Updated README, dev dependencies and tracker. All generated files remain under ignored data/processed/retail.
- Ran .\.venv\Scripts\python.exe -m app.analytics.workbook with RETAINIQ_WORKBOOK pointing to the private sibling XLSX. Both eight-column headers matched. Read-only extraction took 56.29 seconds. Sheet counts 525,461 and 541,910 sum to 1,067,371 (delta zero). Date span 2009-12-01 to 2011-12-09. Missing customer IDs 243,007 and descriptions 4,382. No invalid dates.
- Ran .\.venv\Scripts\python.exe -m app.analytics.audit in 5.11 seconds. Raw signed GBP 19,287,250.568 less 22,523 overlap lines (377,488.45), 6,029 nonpositive prices (-158,676.14) and one positive cancellation (373.57) gives 19,068,064.688 before rounding. Cross-sheet matches span 1–9 December 2010. Preserved 11,802 included repeat occurrences.
- 1,019,654 sales and 19,164 refunds yield 1,038,818 included lines. Line rounding gives GBP 19,068,064.67 (identified 16,343,669.02 plus anonymous 2,724,395.65). Inspect nonpositive prices and flagged extremes before business use. 5,878 identified buyers have purchases. Separate scenario covers 3,223 product codes. Stock and costs remain unknown in the source.
- Ran .\.venv\Scripts\python.exe -m app.analytics.charts, pip check and python -m pytest -q --tb=short in the child environment. Ten tests passed including the earlier AppTest suite. Executed notebook code cells without saving outputs and checked both SVG charts reconcile to the same pence total.
- Manual check: open the local sales.html and inspect the partial final month. Database import remains pending. Viva question: Why keep anonymous sales? They contribute to revenue but cannot establish individual repeat purchases.
- Suggested commit: feat(data): reconcile retail history and isolate demo inventory estimates

## 05 Database and Import

- Approved Step 04 commit f3c1423 was pushed and verified against origin/main. No approval for Step 05 publication yet.
- Added app/db/001_initial.sql, database.py and import_history.py, tests/test_database.py and updated the db package, requirements.txt, README and progress. SQLAlchemy 2.0.44 manages SQLite. The private database under data/ is excluded from Git.
- Ran .\.venv\Scripts\python.exe -m app.db.import_history twice. First run added 1,038,818 lines in 109.32 seconds. Second added zero in 51.66 seconds. Both returned 1,906,806,467 pence. Grouped by invoice number within source after finding 83 numbers with varying line times but matching day, customer and country.
- Independent read-only DuckDB and SQLite checks agreed on lines, net pence, 48,368 invoices, 4,932 products and 5,939 customer IDs including refund-only IDs. Invoice totals, PRAGMA quick_check and foreign_key_check passed. No stock, costs, payments, movements, receivables or customer contact details were invented.
- Ran pip check, pip install --dry-run --no-index -r requirements-dev.txt and python -m pytest -q --tb=short with the project interpreter. All 13 tests passed including temporary database migration, foreign keys on concurrent connections, rollback, repeat import and historical isolation. git check-ignore confirmed database and journal exclusion.
- Manual check: repeat the documented offline import on the unchanged snapshot and expect added=0. The UI still uses previews. Login and role checks are next.
- Viva question: Why is invoice number insufficient as a line ID? An invoice can contain repeated products. The workbook sheet and source row preserve individual occurrences.
- Suggested commit: feat(db): migrate SQLite schema and import retail history atomically

## 06 Login and Roles

- Added app/services/auth.py, app/db/002_sessions.sql and tests/test_auth.py. Updated app/main.py, app/components/shell.py, app/db/database.py, requirements.txt, tests/test_database.py, tests/test_foundation.py, README and progress. The prior approved Step 05 commit is on main.
- Installed bcrypt 5.0.0 in the project environment. Added local bootstrap, sign-in, Admin-only Staff creation, per-session logout, eight-hour expiry, automatic revocation and role-filtered navigation. Business modules are still previews. Only the engine is shared across sessions.
- Ran .\.venv\Scripts\python.exe -m pip check and .\.venv\Scripts\python.exe -m pytest -q --tb=short. Fixed the initial Staff sidebar assertion to allow the shared tagline. All 16 tests passed including independent Admin and Staff sessions, direct page and service denial, disabled accounts, role changes, expiry, password hashing, audit content and database regressions.
- Ran migrate(engine_for()) with the child interpreter. Verified schema 2, foreign keys and unchanged counts of 1,038,818 lines, 5,939 customers and 48,368 invoices. AppTest confirmed Create first Admin on the real local database with zero accounts. No test credentials were added to it. git check-ignore confirmed database and journal exclusion.
- Manual check pending: launch on localhost, set your own first Admin credentials, sign in and create a Staff account under Users and settings. Sign out and verify Staff sees six pages. No push until approved.
- Viva question: Why check services when a menu is hidden? A direct request can bypass navigation, so each protected operation must verify the current session.
- Suggested commit: feat(auth): add local Admin setup and role-based Streamlit sessions

## 07 Inventory

- Verified the approved Step 06 commit 5ae0967 on origin/main. Step 07 requires separate push approval.
- Added app/services/inventory.py, app/components/inventory.py and tests/test_inventory.py. Updated app/main.py, tests/test_foundation.py, README and this tracker. FR-03 to FR-05 cover live products, optional Admin cost, search and filters, stock alerts, editing and deactivation. Adjustments require a reason and reconcile within the write transaction.
- Ran .\.venv\Scripts\python.exe -m pip check and .\.venv\Scripts\python.exe -m pytest -q --tb=short. No dependency issues. All 21 tests passed including Streamlit creation and adjustment, Staff cost isolation, duplicate codes, invalid inputs, status boundaries, ledger reconciliation and rollback. Tests used isolated SQLite files.
- Read-only SQLite inspection found 4,932 historical products, no live items and no movements. No demo values imported. Manual check: refresh Inventory, add an actual item and compare opening quantity with its ledger. Browser visual review and checkout enforcement for inactive items remain pending.
- Viva question: Why record deltas? Their sum independently verifies the current balance and preserves who changed stock and why.
- Suggested commit: feat(inventory): manage live products and reconcile stock movements

## 08 Checkout and CSV

- Rechecked approved Step 07 publication after a remote discrepancy. Both git ls-remote and GitHub API verified 64c04ca on main. Step 08 requires separate approval.
- Added app/components/sales.py, app/services/sales.py, app/services/history_csv.py, app/db/003_checkout.sql and tests/test_sales.py. Updated the migration list, inventory movements, app routing, foundation and database tests, README and tracker.
- Ran .\.venv\Scripts\python.exe -m pip check and .\.venv\Scripts\python.exe -m pytest -q --tb=short. All 26 tests passed. Verified GBP 400 total, 250 paid and 150 due, signed-out denial, blocked customer, inactive item, unchanged historical prices, one winner for the last unit, duplicate submit, forced rollback after movement one, CSV validation, replay and conflicts. Streamlit AppTest saved a synthetic bill and opened the upload screen.
- Applied migrate(engine_for()) twice. Schema version 3, foreign key check clean. Counts unchanged for users, customers, products, invoices, items, payments and movements. All three new tables empty. git check-ignore confirmed SQLite and CSV exclusion.
- Manual check: open Sales entry and download the CSV template. Preview a historical file without confirming to avoid writes. Real checkout requires live stock. A full ledger screen follows in Step 09.
- Viva question: Why lock before checking stock? Concurrent sales must see the balance after the previous writer commits.
- Suggested commit: feat(sales): add atomic checkout and validated historical CSV imports

## 09 Customer Ledger

- Verified approved Step 08 commit 97e67e3 on GitHub main via git ls-remote and the API. Step 09 publication requires separate approval.
- Added app/components/customers.py, app/services/customers.py, app/db/004_ledger.sql and tests/test_customers.py. Updated routing, migrations, database and Streamlit tests, README and this tracker. Admin views cover source-specific search, ranking, accounts, bills, payments and blocking. Historical labels are display-only.
- Applied migrate(engine_for()) twice. Verified schema version 4, foreign keys and unchanged counts for users, customers, items, payments and both invoice tables. The initial workbook view reconciled 48,368 bills to 1,906,806,467 pence with no assumed payments.
- Ran .\.venv\Scripts\python.exe -m pip check and .\.venv\Scripts\python.exe -m pytest -q --tb=short. All 31 tests passed. Covered partial and full settlement, retries, excess payments, stale balances, audit reasons, blocking, reactivation, Staff denial, refunds, year rollover and leap day. Streamlit AppTest exercised payments and block/unblock on disposable records.
- Manual check: open Customers and bills, select Workbook and search for 14030 in Customer ledger. Check the display label, country and unknown payments. Browser visual review remains pending.
- Viva question: Why separate historical and live balances? A sales record alone cannot establish whether a customer still owes money.
- Suggested commit: feat(ledger): add Admin customer history, settlements and blocking

## 10 Dashboard and Revenue

- Confirmed approved Step 09 commit ae13057 on main via git ls-remote and the GitHub API. Step 10 is a separate local commit pending approval.
- Added app/services/analytics.py, app/components/analytics.py and tests/test_analytics_dashboard.py. Replaced the placeholder dashboard in app/components/shell.py and updated app/main.py, tests/test_foundation.py, requirements.txt, README and progress. Installed Plotly 6.5.0 into the virtual environment.
- Ran .\.venv\Scripts\python.exe -m pip check and .\.venv\Scripts\python.exe -m pytest -q --tb=short. All 35 tests passed, including refunds, mixed categories, distinct orders, first buyers, partial payments, fresh reads, year rollover, leap day, zero baselines and Staff chart isolation.
- Compared read-only workbook snapshots to independent SQLite totals for current and prior day, week, month and year. All eight matched on pence, units and purchase invoices. The default 1–9 December 2011 selection returned GBP 433,686.01, 819 orders, GBP 529.53 average, 28 new buyers and 230,668 net units. Prior 1–9 November sales were GBP 429,039.49. Date-indexed queries avoid sorting all historical lines by invoice.
- Workbook category rules are estimates. 3,201 of 4,932 codes were unclassified. No historical cash receipts, stock or customer balances were assumed. Fresh transaction reads avoid stale result caches. Charts and live receipts were exercised with automated fixtures. Manual browser review remains pending.
- Manual check: open Dashboard, select Workbook and Month with app date 9 December 2011. Compare the above values, then switch chart styles and inspect Revenue.
- Viva question: Why can receipts differ from net sales? A payment can arrive in a later period than its invoice.
- Suggested commit: feat(analytics): connect role-aware dashboard and revenue comparisons

## Step 11 — Churn features

Step 10 commit c849dc0 was pushed to origin/main and verified. Step 11 is local pending approval.

Added app/ml/features.py, app/ml/build_features.py, notebooks/02_churn_features.ipynb, tests/test_churn_features.py and docs/CHURN_FEATURES.md. Updated app/ml/__init__.py, requirements-ml.txt, README.md, docs/TRACEABILITY.md and PROGRESS.md.

Checks from the project root using .\.venv\Scripts\python.exe

- -m app.ml.build_features --horizon 90 built five development snapshots with 20,094 buyer-date rows and 19 predictors in 2.59 seconds. Four expanding folds have fully observed training labels.
- Executed Notebook 02 code cells in order via Python stdin from JSON. All assertions passed. Check the four fold counts against docs/CHURN_FEATURES.md and confirm the reserved date 2011-09-09.
- -m pip check found no broken requirements. -m pytest -q --tb=short passed all 38 tests including synthetic cutoff, day 90, day 91, censoring and future invariance checks.

Viva question — Why wait for the training label window to close before validation? A label still in progress would use outcomes unavailable at the validation date.

Next file is Codex-Prompts/12-Train-Churn.txt. Training, model selection and final evaluation remain pending. No final test cohort was generated.

Suggested commit — feat(ml): build churn features and chronological validation cohorts

## Step 12 — Train churn

Step 11 commit 2545cf3 was pushed and verified on origin/main. Step 12 is local pending approval.

Added app/ml/train_churn.py, notebooks/03_train_churn.ipynb, tests/test_train_churn.py and docs/CHURN_TRAINING.md. Updated requirements-ml.txt, requirements-dev.txt, README.md, docs/TRACEABILITY.md and PROGRESS.md.

Commands run with .\.venv\Scripts\python.exe from the project root

- -m pip install --only-binary=:all: scikit-learn==1.8.0 xgboost==3.2.0 joblib==1.5.3 succeeded. A redundant download retry was stopped once the installer resumed.
- -m pytest tests/test_train_churn.py -q --tb=short passed both synthetic checks before full training.
- -m app.ml.train_churn --horizon 90 selected logistic regression by highest mean validation average precision (0.8053). Test PR-AUC 0.8152, recall 0.8372, precision 0.7281 on 5,281 historical buyers. Reload parity passed. See docs/CHURN_TRAINING.md for all metrics and limitations.
- Ran Notebook 03 code cells via Python stdin from JSON. Verify run 20261221T143737159894Z shows logistic and 5,281 test buyers. git check-ignore confirmed both generated files are private.
- -m pip check passed. -m pytest -q --tb=short passed all 40 tests in 126.76 seconds.

Viva question — Why evaluate only the selected model on the held-out date? Choosing a model using those results would bias the estimate of future performance.

No training blockers. Live performance is unknown. Next file is Codex-Prompts/13-SHAP-and-Churn-Page.txt.

Suggested commit — feat(ml): train and evaluate churn classifiers on chronological folds

## Step 13 — SHAP and churn risk

Step 12 commit 941ce06 was pushed and verified on origin/main. Step 13 is local pending approval.

Added app/ml/churn_score.py, app/services/churn.py, app/components/churn.py, tests/test_churn_page.py and docs/CHURN_RISK.md. Updated app/main.py, tests/test_foundation.py, README.md, docs/TRACEABILITY.md and PROGRESS.md.

Checks with .\.venv\Scripts\python.exe

- -m pytest tests/test_churn_page.py -q --tb=short passed four isolated checks.
- Python stdin smoke test using the saved pipeline, Workbook partitions and temporary SQLite under data verified 5,878 buyers (1,900 Low, 1,547 Medium, 2,431 High). Maximum SHAP reconstruction probability difference was 7.78e-16 or less. Blocking a test identity hid it immediately and refresh excluded it. No shop data was changed.
- -m pip check passed. Initial -m pytest -q --tb=short found an outdated navigation preview assertion. Replaced it with checks for the actual empty page and refresh button. Rerun passed all 44 tests in 42.32 seconds.

Manual check — Admin > Churn risk > Workbook > Refresh scores. Search 14030 and review the Low band and contributions if unblocked. Live performance is unverified. No training on page reruns.

Viva question — Why do SHAP contributions sum to log odds? Logistic regression combines features linearly before applying the logistic function to obtain probability.

Next file is Codex-Prompts/14-Forecast.txt. No blocking checks remain.

Suggested commit — feat(churn): add admin risk review with versioned scores and linear SHAP

## Step 14 — Forecast

Step 13 commit 76dac9a was pushed and verified on origin/main. Step 14 is local pending approval.

Added app/ml/forecasting.py, app/ml/train_forecast.py, app/services/forecast.py, app/components/forecast.py, notebooks/04_forecast.ipynb, tests/test_forecast.py and docs/FORECAST.md. Updated requirements-ml.txt, app/main.py, tests/test_foundation.py, docs/TRACEABILITY.md, README.md and PROGRESS.md.

Commands run with .\.venv\Scripts\python.exe

- -m pip install --only-binary=:all: prophet==1.3.0 installed Prophet and cmdstanpy 2.0.0. -m pip check passed.
- -m pytest tests/test_forecast.py -q --tb=short passed three tests.
- -m app.ml.train_forecast --source retail_ii produced private run 20261221T160350453008Z. XGBoost led by MAE on net sales (£12,815.94) and units (6,207.52). Prophet led on top products (151.31 units). See docs/FORECAST.md for all scores and limitations.
- Executed Notebook 04 code cells via Python stdin. Verified dates and winners. A temporary SQLite AppTest using the actual report confirmed 30 daily rows, five products and quantity-only Staff access. git check-ignore confirmed the report stays private.
- -m pytest -q --tb=short passed all 47 tests in 150.65 seconds. Twelve upstream Prophet warnings concern future pandas compatibility.

Manual check — Admin > Forecast > Workbook > Refresh Predictions. Verify 10 Dec 2011 through 8 Jan 2012. Publishing to the shop database uses the Admin button. No live invoices existed for live forecasting.

Viva question — Why choose top products again at every origin? Using later sales rankings would leak future demand into validation.

Next file is Codex-Prompts/15-Inventory-Insights.txt.

Suggested commit — feat(forecast): backtest daily demand and publish role-aware 30-day estimates

## Step 15 — Inventory insights

Step 14 commit f78f541 was pushed and verified on origin/main. Step 15 is local pending approval.

Added app/services/insights.py, app/components/insights.py, tests/test_insights.py and docs/INVENTORY_INSIGHTS.md. Updated app/main.py, tests/test_foundation.py, README.md, docs/TRACEABILITY.md and PROGRESS.md.

Checks using .\.venv\Scripts\python.exe

- -m pytest tests/test_insights.py -q --tb=short passed three tests. Stock 25, daily demand 10, standard deviation 2 and four lead days gave 6.6 safety units, a 46.6 reorder point, 22 suggested units and 2.5 days of cover.
- Python stdin with PRAGMA query_only=ON compared workbook quantities against Step 04 demo_inventory.parquet. All 3,223 simulated quantities matched. The other 1,709 of 4,932 products had unknown stock. Sequential scanning reduced this check from 13.59 to 2.64 seconds locally.
- -m pip check passed. -m pytest -q --tb=short passed all 50 tests in 33.86 seconds with 12 existing Prophet pandas deprecation warnings.

Manual check — Inventory insights > Workbook > Simulate stock and 7-day lead time. Check the Reorder and Fast movers views. Live stock remains unchanged. Real historical quantities and lead times remain unavailable.

Viva question — Why is the order zero at the reorder point? This rule fills only the shortfall to the point. Equality leaves no shortfall.

Next file is Codex-Prompts/16-Reports.txt. No outstanding verification blockers.

Suggested commit — feat(inventory): add stock cover, replenishment and role-based inventory insights

## Step 16 — Reports

Step 15 commit fb3249b was pushed and verified on origin/main. Step 16 is local pending approval.

Added app/components/reports.py, app/services/reports.py, tests/test_reports.py and docs/REPORTS.md. Updated app/main.py, tests/test_foundation.py, requirements.txt, README.md, docs/TRACEABILITY.md and PROGRESS.md.

Checks using .\.venv\Scripts\python.exe

- -m pytest tests/test_reports.py tests/test_foundation.py -q --tb=short initially exposed a CSV test parsing fractional demand as integer. Updated the fixture to 4.25 units and checked as Decimal. Added signed workbook refunds and CSV source checks. Rerun passed 19 checks.
- -m pip check found no dependency conflicts. -m pytest -q --tb=short passed 61 tests in 40.95 seconds with 12 existing Prophet pandas warnings.
- Reopened synthetic Excel and CSV outputs. Verified date boundaries, amounts, leading zeros, Unicode, neutralized text, blocked identities, Staff denial and revoked access. git check-ignore confirmed CSV and XLSX files are excluded.

Manual check — Reports > Customer ledger > Workbook > 14030. Compare bill numbers and totals with the ledger. No real exports were retained.

Viva question — Why check authorization again on download? The preview may still be visible after the user's access changes.

Next file is Codex-Prompts/17-Settings-Backup-Help.txt. No pending verification blockers.

Suggested commit — feat(reports): add filtered Admin CSV and Excel downloads

## Settings, backup and help

Reports and README commits e2877c5 and 4411284 were published and verified. The new module is local pending approval.

Added app/services/admin.py, app/components/administration.py, app/db/005_contact.sql, tests/test_admin.py and docs/RESTORE.md. Updated app/main.py, app/db/database.py, components for analytics, customers, inventory, churn, forecast and reports, services for churn, forecast, insights and reports, app/ml/churn_score.py, app/ml/train_forecast.py, tests/test_database.py, tests/test_foundation.py, tests/test_reports.py, README.md, docs/CHURN_RISK.md, docs/TRACEABILITY.md and PROGRESS.md.

Checks with .\.venv\Scripts\python.exe

- -m pytest tests/test_foundation.py tests/test_churn_page.py tests/test_reports.py -q --tb=short and -m pytest tests/test_admin.py tests/test_foundation.py -q --tb=short exposed obsolete field-count and button-position assumptions. Updated the navigation test to target labels.
- -m pip check passed. -m pytest -q --tb=short passed all 65 tests in 64.86 seconds with 12 existing Prophet pandas warnings.
- Isolated SQLite restore returned integrity ok, zero foreign key violations and zero sessions. Totals matched one bill, 17 units, 3000 pence sold, 1000 paid and 2000 outstanding. The original test session remained valid.
- Python stdin AppTest using a disposable version 4 database verified migration to version 5 twice, existing settings preservation, saving a low-stock default and the download control. No live restore performed.

Manual check — Open Users and settings > Preferences and Help Center > Contact. A local submission appears in the Admin inbox. The backup excludes trained models and raw data. Optional Gmail notifications were subsequently added. See the contact update below.

Viva question — Why remove sessions from the snapshot? A restored database should require fresh authentication.

Next file is Codex-Prompts/18-Integration-and-UI.txt. No outstanding verification blockers.

Suggested commit — feat(admin): manage accounts, preferences, backups and local support

## Contact notifications

Added app/services/contact_mail.py and updated app/services/admin.py, app/components/administration.py, tests/test_admin.py, .env.example, README.md and this tracker. Gmail notifications use a fixed local account after the inbox transaction commits. The private .env stays ignored. Live delivery awaits a Google App Password and has not been tested. No external messages were sent.

Project Python -m pip check passed. -m pytest -q --tb=short passed 66 tests with 12 existing Prophet warnings. Mock SMTP verified the recipient, reply address, acceptance, failed authentication and local fallback. Next roadmap file remains 18-Integration-and-UI.txt.

## Integration and UI

Published 17f1cee and ae2dff0 to origin/main and verified the remote revision. Private Gmail settings were excluded. The integration commit is local pending approval.

Updated app/main.py, components administration, analytics, customers, forecast, sales and shell, services analytics and forecast, tests/test_forecast.py, README.md, docs/TRACEABILITY.md and PROGRESS.md. Added tests/test_integration.py, tests/browser_smoke.py and docs/INTEGRATION.md.

Commands and evidence using .\.venv\Scripts\python.exe

- -m pytest tests/test_integration.py -q -s --tb=short passed the synthetic shop workflow and all eleven AppTest pages. First authenticated renders ranged from 0.136 to 0.855 s and five-run warm medians from 0.014 to 0.065 s. See docs/INTEGRATION.md for target coverage, measurements and scope.
- Read-only Python stdin workbook check covered 4,932 products. First inventory estimate took 3.456 s and median warm computation took 1.449 s.
- -m pip check passed. -m pytest -q --tb=short passed 68 tests locally in 73.70 s and on a temporary git checkout-index export in 198.55 s using the same venv. Both reported 12 existing Prophet pandas warnings.
- Installed Playwright 1.66.1 with -m pip install --target .venv/browser-tools --only-binary=:all: playwright. Ran tests/browser_smoke.py using headless Chrome on localhost. Keyboard login and navigation, 11 desktop and narrow layouts and logout passed. On a clean export Windows briefly locked the demo file during cleanup. Added bounded retry for WinError 32 and reran the clean browser test successfully including cleanup.

Manual checks pending — Unassisted usability observation, physical touch and assistive technology checks, full workbook browser timings and testing on a second machine. No live sales or email were created.

Manual check — Select Live shop on Dashboard, open Forecast and confirm Live shop remains selected.

Viva question — Why cache category labels only? Their mapping is deterministic while roles, money and stock can change between requests.

Next file is Codex-Prompts/19-Documentation-and-Viva.txt.

Suggested commit — feat(ui): streamline navigation and verify integrated retail workflows

## Appearance update

Published 085be17 to origin/main with approval and verified the remote head. Updated .streamlit/config.toml, app/components/shell.py, app/main.py and tests/browser_smoke.py with native Light, Dark and System choices, navigation contrast, metric styling, page descriptions and theme guidance.

Ran .\.venv\Scripts\python.exe tests/browser_smoke.py with Playwright on PYTHONPATH from .venv/browser-tools. Chrome 159 switched Light to Dark, retained Dark on sign-in, visited all eleven pages at 1366 and 390 px and switched back. Changed the test to target the menu controls by ID. Restored the Staff tagline after the first regression check. The project venv passed pip check and python -m pytest -q --tb=short (69 passed including the pending demo test, 12 Prophet warnings). Check the theme after restarting the existing server.

## Step 19 — Documentation and viva

Built the setup and two-invoice walkthrough in README.md, operator guide and ERD in docs/GUIDE.md and historical evaluation and viva questions in docs/EVALUATION.md. Added app/demo.py, a regression in tests/test_analytics_dashboard.py and .github/workflows/tests.yml. Limited discovery to tests in pytest.ini after pytest also found the disposable copy. UI commit 0515b51 remains local.

Verified on D in data/verify19 with a source-only copy including the new demo and tests. No .env, workbook, existing database or trained artifacts. Created the environment with .\.venv\Scripts\python.exe -m venv data/verify19/.venv and ran the fresh Python 3.11.9 interpreter with the following commands.

- python -m pip install --disable-pip-version-check -q -r requirements-dev.txt and python -m pip check passed.
- python -m app.demo generated the CSV. python -m pytest -q --tb=short passed 69 tests in both environments with 12 upstream Prophet deprecation warnings each. The demo regression confirmed preview, repeat import, file protection, two orders, two new buyers and £23 net sales.
- python tests/browser_smoke.py passed on the fresh copy with external Playwright tooling. Local Streamlit startup, login, both palettes, keyboard access, all pages at both widths and logout passed.
- Checked relative links and referenced Python module paths. All four notebooks already had only kernelspec metadata with empty cell metadata, no execution counts and zero outputs. Optional private training was not repeated. Remote CI awaits approved push.

Manual check — try the README demo in a separate shop. Viva — Why does the demo use CSV history? It tests totals and repeat imports while keeping live stock unchanged.

Suggested commit — docs: document retail workflows and verify setup with a synthetic demo

Next file is Codex-Prompts/20-GitHub-Repository.txt.

## Step 20 — GitHub repository review

Only PROGRESS.md changed. The approved UI and documentation commits 0515b51 and 881129c were already on the existing private ibrar-ds/RetainIQ repository. No duplicate push or configuration changes were necessary.

- git status -sb, git branch -vv, git remote -v and git config --local confirmed a clean main tracking origin/main, both URLs at https://github.com/ibrar-ds/RetainIQ.git and the ibrar-ds GitHub no-reply identity.
- gh auth status -h github.com with output suppressed, gh api user and gh repo view verified ibrar-ds has Admin access and main is the default branch.
- git ls-remote --symref origin HEAD refs/heads/main, git fetch origin, git log origin/main -4 --oneline and git rev-list --left-right --count HEAD...origin/main confirmed 881129c on both sides with zero divergence before this record.
- git fsck --full --no-dangling and git diff --check origin/main HEAD were clean. Reviewed historical paths with git log --all --format= --name-only. No matching private file paths were found. git check-ignore covered the environment, secrets, CSV, SQLite and model examples.
- gh run watch and gh run view --log confirmed successful run 50884194597 for 881129c. pip check passed and pytest reported 69 passed, 12 warnings in 77.74 seconds.

Manual check — open Actions and verify the successful Synthetic tests run for 881129c.
Viva — Why fetch before publishing? Fetch updates remote tracking references so we can compare histories without changing our working files.

Pending separate approval for publishing this review.
Suggested commit — docs: record GitHub access, history and CI verification

## User-requested appearance and analytics revision

Updated .streamlit/config.toml, app/main.py, app/components/shell.py and app/components/theme.html. The toolbar replaces Deploy with Default (navy), White and Black. The browser remembers the selection locally. Navigation labels and icons align to the left, the skip link appears on focus and the larger brand includes an inline vector mark. Updated app/components/analytics.py with grouped bars, running totals, period differences and horizontal product rankings. Updated README.md, docs/GUIDE.md, docs/INTEGRATION.md and this tracker.

- Project Python ran -m pip check and -m pytest -q --tb=short. All 70 passed with 12 Prophet warnings. tests/test_analytics_dashboard.py covers refunds, unequal periods, unavailable averages and Staff restrictions. A separate in-memory AppTest script with disposable April and May CSV sales rendered three plots for each of the four chart selections.
- Ran .\.venv\Scripts\python.exe tests/browser_smoke.py with .venv/browser-tools on PYTHONPATH. The first alignment assertion also counted the separate sidebar collapse control. Scoped it to navigation icons and verified the twelve labels and icons, keyboard focus, all three palettes, remembered selection, hidden Deploy and eleven pages at desktop and narrow widths in Chrome 159.
- Manual check after a Streamlit restart: choose Workbook and Month, toggle Compare periods and inspect the change bars. The toolbar depends on the pinned Streamlit frontend. Recheck after upgrades. No remote changes.

Viva — Why exclude running totals for average order value? A cumulative average requires total sales divided by total orders. Adding daily averages produces a misleading value.

## Sidebar and dashboard design follow-up

Replaced the missing inline SVG with a three-bar HTML/CSS mark at login and in navigation. Added a compact theme dropdown, charcoal sidebar, red active item, grouped sales cards and adjacent product and inventory panels. Removed the decorative heading stripe. Changed .streamlit/config.toml, app/main.py, app/components/shell.py, theme.html and analytics.py, tests/browser_smoke.py, README.md and docs/GUIDE.md.

Project Python passed -m pip check and -m pytest -q --tb=short (70 passed, 12 Prophet warnings). Ran tests/browser_smoke.py with Playwright on PYTHONPATH from .venv/browser-tools. Verified the logo dimensions, absence of the heading stripe, theme choices and layout at 1366 and 390 pixels in Chrome. Inspected the White dashboard screenshot from a disposable empty shop. Pending user review before pushing to origin/main.

## Theme and logo correction

Restored the trend arrow in app/components/shell.py and updated the tab icon in app/main.py. Replaced the red accents with theme-specific navigation and a preview menu in .streamlit/config.toml and app/components/theme.html. Updated README.md, docs/GUIDE.md and tests/browser_smoke.py.

Project Python passed -m pip check and -m pytest -q --tb=short (70 passed, 12 upstream warnings). Inspected all three palettes in Chrome with an empty test shop and corrected the navy input backgrounds in Black. Reran tests/browser_smoke.py with Playwright on PYTHONPATH from .venv/browser-tools. All eleven pages passed at both widths, including checks for logo decoding, keyboard selection, Escape and saved appearance. Preview images stay outside Git. No remote changes.

## Signed-in toolbar

Added app/services/toolbar.py and app/components/toolbar.py. Updated app/main.py, app/components/theme.html and app/components/analytics.py to display live stock alerts, ten recent audit events and account-specific Dashboard and Revenue defaults alongside the existing theme control. Updated tests/test_admin.py, tests/browser_smoke.py, README.md and docs/GUIDE.md.

The project venv passed python -m pip check and python -m pytest -q --tb=short (71 tests, 12 Prophet warnings). Verified role isolation, expired access after logout, stock limits and saved defaults on a second login. After fixing header click interception, python tests/browser_smoke.py with Playwright on PYTHONPATH passed Chrome 159 checks for the three tools, saving and applying a comparison default, activity on mobile and eleven pages at both widths. Inspected screenshots with synthetic products outside Git.

Manual check — open the bell after recording a live stock change. Events show UTC. Alerts refresh on app interaction. No background notifications. Pending approval for origin/main.
Viva — Why scope preferences by account? Staff can choose their own display defaults without changing shop rules or another user's settings.

## Step 21 — Publication review

Only PROGRESS.md changed in this review. gh api user and gh repo view verified ibrar-ds has Admin access to private ibrar-ds/RetainIQ. git remote -v confirmed both URLs. After git fetch origin, git rev-parse HEAD and git ls-remote origin refs/heads/main both returned daefdfd24e172f1b77445cabf43d58548a95926a before this record. git rev-list --left-right --count HEAD...origin/main returned 0 and 0. The previous push included b334d8d, 901059c, afcac67, fde0446 and daefdfd. gh pr list reported no open PRs.

- git status -sb, git fsck --full --no-dangling, git diff --check origin/main..HEAD and git diff --cached --check passed. git check-ignore covered private settings, datasets, models, environments, backups and reference folders.
- Reviewed git ls-files and historical paths. A local Python scan using git rev-list --objects HEAD and git cat-file --batch checked 26 commits and 256 file versions across 101 paths. Largest file was 44,023 bytes. Four notebooks had no outputs, execution counts, attachments or unexpected metadata. The only contact pattern matched a mocked SMTP fixture. No private payloads or large binaries identified by these checks.
- Project venv python -m pip check passed. python -m pytest -q --tb=short passed 71 tests with 12 Prophet warnings in 182.11 seconds. python tests/browser_smoke.py with .venv/browser-tools on PYTHONPATH passed Chrome 159 desktop and narrow checks on all eleven pages.
- gh run list and gh run view 50901615948 --log confirmed 71 passed and 12 warnings on daefdfd. Manual check — compare the main commit with the Actions run head.

Suggested commit — docs: record repository and test verification for handover
The user approved publication of the review before the fresh clone.

## Step 22 — Fresh clone and handover

- git fetch origin and git push -u origin main published the approved review. git ls-remote origin refs/heads/main matched git rev-parse HEAD in the original checkout and the new clone at b39215faa7174f8042515d57906ab1b8c6c60cb8.
- From the workspace parent, git clone --branch main --single-branch https://github.com/ibrar-ds/RetainIQ.git verify22 produced a clean checkout with no private files. In verify22, py -3.11 -m venv .venv created an isolated Python 3.11.9 environment. Used .venv/Scripts/python.exe for -m pip install -q --disable-pip-version-check -r requirements-dev.txt, -m pip check, -m app.demo and -m pytest -q --tb=short. All passed. 71 tests took 268.47 seconds with 12 upstream Prophet warnings.
- Launched python -m streamlit run app/main.py on a free loopback port. Chrome used external Playwright tooling. Verified login, missing models including refresh, CSV upload, partial bill lookup and sign-out. The first browser check matched a hidden grid cell. Retried with visible text. SQLite confirmed totals and zero prediction rows. Streamlit AppTest confirmed the demo totals. After Windows released the test database handles, removed only the two verified synthetic databases. The clone retains its environment and demo CSV for first Admin setup.
- git check-ignore verified local exclusions. Tested workbook path precedence using temporary placeholders. No private workbook, training or live email. Same laptop only.
- gh run watch and gh run view --log confirmed Actions run 50904603952 passed 71 tests with 12 warnings. To address the Node 20 warning, verified Node 24 action manifests and inputs via gh api and pinned checkout and setup-python in .github/workflows/tests.yml. Checked that only the two action references changed. Remote execution of this update awaits approval.
- Added docs/HANDOVER.md with commands, limitations and a timed demonstration. Updated README.md and this tracker. No application changes.

Manual check — follow the CSV exercise in the isolated clone. Viva — What does the clone test demonstrate? Committed code and declared dependencies support a synthetic shop without the developer's local data.
Suggested commits — ci: pin Node 24 actions for Windows verification and docs: record verified setup and five-minute handover
End of numbered roadmap. No further publication without approval.

## Local pie chart revision

Replaced Area with Pie on Dashboard, Revenue and Quick settings. Existing saved Area preferences resolve to Pie without changing other preferences. Average order value stays on Bar or Line. Negative groups use Bar and periods without a positive total have no pie. Updated app/components/analytics.py, app/services/toolbar.py, tests/test_admin.py, tests/test_analytics_dashboard.py, README.md and docs/GUIDE.md.

The project venv passed python -m pip check and python -m pytest -q --tb=short (72 passed, 12 upstream warnings). A Chrome probe using tests/browser_smoke.py with synthetic CSV sales verified default pies on both pages, removal of Area, switching to Line and back, and desktop and narrow layouts. Manual check — open Dashboard, choose Month and compare the weekday percentages. Left uncommitted and unpublished at the user's request.

## Local analytics visuals

Added progress rings, stock and goal bars, period comparison and radial report summaries. Updated app/components/{visuals.py,visuals.css,shell.py,analytics.py,churn.py,insights.py,reports.py}, app/services/{analytics.py,reports.py}, tests/{test_analytics_dashboard.py,test_reports.py} and docs/GUIDE.md. Goals use existing settings. No schema migration.

Project venv python -m pip check passed. python -m pytest -q --tb=short passed 74 tests with 12 Prophet warnings. Isolated Chrome checks covered 21 of 30 orders, the revenue comparison, all 65 sales records in Reports, two stock products and dashboard layouts at 1366 and 390 pixels. Manual check — set a monthly target as Admin and change the period. No blockers or further numbered step. No commit or push requested.

## Workbook world map

Added app/components/world.py, world.geojson and world-atlas-LICENSE.txt, app/services/geography.py, Dashboard integration, docs/GUIDE.md and tests/test_analytics_dashboard.py. Project venv python -m pytest tests/test_analytics_dashboard.py tests/test_churn_page.py -q --tb=short passed 12 tests. Isolated Chrome probe checked four metric options and rendering with Plotly CDN blocked. Synthetic data had no saved risk scores. Manual check on Workbook with saved scores remains. Local server health OK. No commit, push or next step.

## Editable field suggestions

Updated app/components/suggestions.py, inventory.py, insights.py, sales.py, customers.py, administration.py, tests/test_foundation.py, tests/test_admin.py and docs/GUIDE.md. Project venv python -m pytest -q --tb=short tests/test_foundation.py tests/test_admin.py tests/test_insights.py tests/test_inventory.py tests/test_sales.py tests/test_customers.py passed 33 tests. Chrome with an isolated database verified new typed entries and reuse after saving. Manual check — open Add item and type a new category followed by Enter. No blockers, commit, push or next roadmap step.

## Sidebar account and sign-out confirmation

Updated app/components/shell.py, app/main.py, tests/test_foundation.py and tests/browser_smoke.py. Project venv python -m pytest tests/test_foundation.py tests/test_auth.py -q --tb=short passed 12 tests. An isolated Chrome check verified the account icon, Cancel and Escape on Inventory and return to sign-in after confirmation. Manual check — open Sign out, then Cancel. No blockers, commit or push.

## Inventory field cleanup

Removed barcode entry and lookup in app/components/inventory.py and app/services/inventory.py. Updated README.md, docs/TRACEABILITY.md and tests/test_inventory.py. Legacy values remain untouched. Project venv python -m pytest -q --tb=short tests/test_inventory.py tests/test_foundation.py tests/test_sales.py tests/test_insights.py passed 23 tests. Manual check — open Add item and Edit item and search by code or name. Other field changes await user approval. No commit or push.

## Inventory lookup and categories

Updated app/components/inventory.py, app/components/suggestions.py, app/services/inventory.py, tests/test_inventory.py and docs/GUIDE.md. Barcode is optional again. The project venv ran python -m pytest -q --tb=short tests/test_inventory.py tests/test_foundation.py tests/test_sales.py tests/test_insights.py with 24 passing tests. Isolated Chrome verified suggested Dairy for Milk, saved category override, code and name lookup and the open panel after Enter. Manual check — load an existing item without saving and verify current stock. No blockers, commit or push.

## Optional inventory notes

Clarified the Notes label and required-field hint in app/components/inventory.py. Added blank create/edit coverage in tests/test_inventory.py and allowed 30 seconds for Streamlit startup after a 3-second timeout. Project venv python -m pytest tests/test_inventory.py tests/test_foundation.py -q passed. No database migration, commit or push.

## README and local verification

Reduced README.md from 175 to 25 lines and retained the setup, demo and configuration anchors. Checked local documentation links and reviewed the staged files. Project venv python -m pip check passed and python -m pytest -q --tb=short passed all 78 tests with 12 Prophet dependency warnings. No pending build checks. Publication awaits approval.

## UI review after handover — Dashboard and Revenue

Updated app/main.py, app/components/{analytics.py,shell.py,theme.html,visuals.css} and tests/browser_smoke.py. The Dashboard now groups sales cards, charts and period controls, with a compact mobile layout. Shared sidebar and header spacing also changed. Project venv python -m pytest -q --tb=short passed 78 tests with 12 Prophet dependency warnings. The isolated Chrome smoke test covered all eleven pages at 1366px and 390px. A separate synthetic workbook check exercised both periods and all three themes. Manual review — compare the Dashboard in Month and Week and review Revenue. The remaining page-specific design review is pending. No commit or push.

## Inventory redesign

Updated inventory and toolbar components and services, visuals.css, requirements.txt, docs/GUIDE.md, database.py and migration 006_product_images.sql. Added tests in test_inventory.py, test_database.py and test_foundation.py. New features include paginated product cards, optional thumbnail uploads, stock and expiry indicators, brand search and a balance preview with stale-stock protection. Expiry alerts cover active stock with dates up to 30 days ahead and do not prevent checkout.

A private pre-migration backup passed quick_check and was excluded from Git. Local sign-in page and schema 6 verified. Project venv pip check passed. python -m pytest -q --tb=short passed 80 tests with 12 upstream warnings. The subsequent database suite passed all four tests including a new version 5 upgrade check. Chrome tested 11 pages at two widths plus photo upload, expiry filtering, stock adjustment and three themes on temporary products. Manual check — open Inventory, choose Cards, select Manage and preview Adjust stock. Next design review is Sales entry. No commit or push.

## Sales entry redesign

Updated app/components/sales.py and visuals.css, app/services/sales.py, tests/test_sales.py and docs/GUIDE.md. Checkout now shows a responsive payment panel, item thumbnails, expiry warnings, amount shortcut and itemised receipt. Historical CSV includes counts before confirmation. No transaction or schema changes.

Project venv python -m pytest -q --tb=short tests/test_sales.py tests/test_foundation.py tests/test_customers.py tests/test_inventory.py passed 29 tests. The subsequent new checkout review test passed separately. Chrome verified sample photo, stock, expiry reminder, full payment, receipt, new bill and CSV import using an isolated shop. Checkout was checked in three themes at 1366 and 390 pixels. Manual review — select a product and compare the balance before and after Pay in full. Next page is Churn risk. No commit or push.

## Churn risk redesign

Verified approved commit 6342130 on origin/main. Local changes in app/components/churn.py, app/components/visuals.css and tests/test_churn_page.py combine risk counts and shares, show filtered exposure and clarify SHAP labels. Scoring and access rules are unchanged.

Project venv python -m pytest -q --tb=short tests/test_churn_page.py tests/test_foundation.py tests/test_reports.py passed 25 tests. Chrome verified synthetic saved scores in Default and White at 1366px and Black at 390px, including mobile search and detail. Local server health returned ok. Manual review pending for Workbook customer 14030. Next design review is Customers and bills. Churn changes remain local.

## Customers and bills redesign

Updated app/components/customers.py, app/components/visuals.css and tests/test_customers.py. Ranked purchase bars open the chosen account directly. Account totals cover all dates, the list summary covers displayed bills and receipt totals cover one bill. No schema or payment logic changes.

Project venv python -m pytest -q --tb=short tests/test_customers.py tests/test_foundation.py tests/test_sales.py tests/test_integration.py passed 23 tests. Chrome checked synthetic rankings in Default and White at 1366px and Black at 390px, then opened the second ledger and settled a temporary bill on mobile. Manual review pending for Workbook and Live shop. Next design review is Forecast. Remote publication awaits approval.

## Forecast redesign

Updated app/components/forecast.py, app/components/visuals.css and tests/test_forecast.py. Added line and bar views, daily average, first peak and prior 30-day comparison. Short histories omit direction and nonpositive baselines omit percentage change. Training, saved estimates and role rules are unchanged.

Project venv python -m pytest -q --tb=short tests/test_forecast.py tests/test_foundation.py tests/test_insights.py tests/test_reports.py passed 28 tests with 12 upstream Prophet warnings. Chrome switched charts on synthetic saved predictions, checking Default and White at 1366px and Black at 390px. Manual check pending for Workbook product estimates. Next page is Inventory insights. Publication awaits approval.

## Inventory insights redesign

Updated app/components/insights.py, app/components/visuals.css and tests/test_insights.py. Added out-of-stock count and filtered comparisons for up to five suggested orders or top sellers. Missing prior sales and unknown workbook stock remain distinct from zero. Simulation stays labelled. No changes to stock calculations or writes.

Project venv python -m pytest -q --tb=short tests/test_insights.py tests/test_foundation.py tests/test_inventory.py tests/test_reports.py passed 35 tests. Chrome verified a temporary shop on Default and White at 1366px and Black at 390px, including mobile chart switching. Manual check pending for actual shop products. Next page is Reports. Remote publication awaits approval.

## Reports redesign

Updated app/components/reports.py, app/services/reports.py, docs/REPORTS.md and tests/test_reports.py. Overview totals cover every filtered row while the preview displays up to 20. Forecast product units remain separate from aggregate units. Unknown workbook payments and stock stay unknown. Downloads still recheck Admin access.

Project venv python -m pytest -q --tb=short tests/test_reports.py tests/test_foundation.py tests/test_integration.py passed 24 tests. Chrome verified synthetic sales on Default and White at 1366px and Black at 390px including mobile Excel and CSV downloads and the breakdown. The first browser attempt timed out selecting the source, then passed after waiting for the Reports page. Manual check pending for actual Workbook reports. Next page is Users and settings. Publication awaits approval.

## Users and settings redesign

Updated app/components/administration.py and tests/test_admin.py. Accounts now shows active roles, inactive accounts and the signed-in user alongside separate creation and access controls. Grouped preferences, per-page activity search and a local message reader preserve existing permissions.

Project venv python -m pytest -q --tb=short tests/test_admin.py tests/test_foundation.py tests/test_integration.py passed 18 tests. Chrome checked synthetic accounts in Default and White at 1366px and Black at 390px including all mobile tabs. The initial browser count assertion was scoped to the Accounts panel and passed on rerun. Manual check pending for local account display. Next page is Help Center. Publication awaits approval.

## Help Center and UI regression review

Updated app/components/administration.py, app/components/visuals.css, docs/GUIDE.md and tests/test_admin.py. Quick guide links reflect the signed-in role. FAQ filters questions and answers, and Contact shows the current delivery mode. No external message sent.

Project venv python -m pytest -q --tb=short passed 87 tests with 12 Prophet pandas deprecation warnings. python tests/browser_smoke.py with local browser tools passed all 11 pages at 1366 and 390 pixels, keyboard login and sign out. Temporary Chrome checks covered three Help Center themes, FAQ, Contact and navigation. After final CSS alignment the FAQ check briefly matched old and new content during rerun. Waiting for one filtered result passed. Manual review and publication approval remain pending.
## 2026-12-24 · Fresh installation audit

Verified GitHub main, local application and isolated Windows clone at a49219f. Created a separate Python 3.11 environment and ran pip install -r requirements-dev.txt, pip check, python -m app.demo and python -m pytest -q --tb=short. All 87 tests passed with 12 Prophet warnings. The synthetic shop test covered partial payment, settlement, stock, role restrictions, prediction pipelines, export and backup integrity. Chrome checked 11 pages at two widths using Playwright from the local browser tools. Repeated demo import added no duplicates. SQLite integrity and foreign key checks passed on the temporary demo.

Updated this tracker and docs/HANDOVER.md. The path and credential-pattern review found a mock credential in a test. No private database, model or .env was needed. Real shop accuracy and external mail delivery remain unverified. No application changes or remote writes.
## 2026-12-24 · Historical model audit

Rebuilt the five churn cohorts and refitted the three candidates in memory. Verified chronological validation PR-AUC and the selected model's holdout metrics against the saved report. Replayed workbook forecasts from read-only SQLite and compared aggregate metrics and seven series. Updated docs/EVALUATION.md with calibration, overfitting and baseline comparisons. No saved models or shop records changed.

Project venv python -m pytest -q --tb=short tests/test_churn_features.py tests/test_train_churn.py tests/test_churn_page.py tests/test_forecast.py passed 13 tests with 12 upstream Prophet warnings. Future work requires new observed outcomes for independent forecast and live churn evaluation. Publication awaits approval.

## Offline model comparison

Removed the approved temporary clone and verified the original environment with pip check. Added app/ml/compare_models.py and tests/test_compare_models.py. Recorded results in docs/EVALUATION.md. Project venv python -m app.ml.compare_models compared four development folds and six historical forecast windows. No production model changes. New observations are needed before promotion.

Project venv python -m pytest -q --tb=short tests/test_compare_models.py tests/test_churn_features.py tests/test_train_churn.py tests/test_churn_page.py tests/test_forecast.py passed 16 tests with 12 upstream Prophet warnings. Publication awaits approval.

## Read-only database and access review

Added app/db/audit.py and updated tests/test_database.py, tests/test_admin.py, docs/RESTORE.md and docs/TRACEABILITY.md. Project venv python -m app.db.audit completed with no reported issues in the initialized shop. Tests used isolated accounts, deliberate ledger discrepancies and a disposable backup. Project venv python -m pytest -q --tb=short passed 92 tests with 12 upstream Prophet warnings.

Rechecked Git exclusions and reviewed Windows file permissions separately. Filesystem access review remains a local deployment action before shared use. No permissions, original database records or external services were changed. Publication awaits approval.

## Workbook performance review

Updated app/components/analytics.py and app/services/analytics.py to skip the prior period when comparison is off. Optimized app/services/insights.py and app/services/reports.py. Added regression coverage in tests/test_analytics_dashboard.py, tests/test_insights.py and tests/test_reports.py and server readiness timing in tests/browser_smoke.py. Recorded read-only SQL, CPU, memory and offline model measurements in docs/INTEGRATION.md. The workbook results matched the baseline.

Checks from the project root with temporary files under .venv

- `.\.venv\Scripts\python.exe -m pytest -q --tb=short` passed 95 tests with 12 upstream Prophet warnings.
- `.\.venv\Scripts\python.exe -m pytest -q -s tests/test_integration.py::test_page_timings` passed all eleven page checks.
- `$env:PYTHONPATH=(Resolve-Path .venv/browser-tools).Path` followed by `.\.venv\Scripts\python.exe tests/browser_smoke.py` passed in Chrome 159 at widths 1366 and 390.

No numbered prompt remains. Optional follow-up is profiling forecast history loading. No model was published. GitHub publication awaits approval.

## Forecast history performance

Fetched origin and verified that main had five local commits and zero remote-only commits. The approved push from a49219f through 0b5d056 was verified with git ls-remote origin refs/heads/main.

Updated app/ml/forecasting.py, app/ml/train_forecast.py and app/ml/compare_models.py to stream daily sales within one SQLite snapshot. Added a regression in tests/test_forecast.py and recorded the read-only comparison in docs/INTEGRATION.md. Median preparation time decreased from 2.93 to 2.55 seconds. Daily arrays matched for the full workbook and the final cutoff. No shop data or published models were changed.

Ran `.\.venv\Scripts\python.exe -m pytest -q --tb=short` with temporary files under .venv. All 96 tests passed with 12 Prophet warnings. No numbered prompt remains. Separate approval is pending for publishing the forecast changes.

## Dashboard review

Forecast commit 71ea585 was pushed and verified on main. GitHub Actions run 51652575140 passed.

Updated app/components/analytics.py, app/components/visuals.css and app/services/analytics.py. The Dashboard can jump from an empty period to the latest matching activity. Comparison help shows previous values. The chart highlights the highest positive time slot before grouping, except for cumulative views and single-slot data. Historical views omit live-only panels.

Updated tests/test_analytics_dashboard.py and tests/browser_smoke.py. With TEMP and TMP inside .venv, ran `.\.venv\Scripts\python.exe -m pytest -q --tb=short` (97 passed, 12 Prophet warnings). With `$env:PYTHONPATH=(Resolve-Path .venv/browser-tools).Path`, ran `.\.venv\Scripts\python.exe tests/browser_smoke.py` (Chrome 159 passed, including the demo CSV date shortcut, peak and 11 page layouts at 1366 and 390 pixels). No numbered prompt remains. Dashboard review and publication approval are pending before moving to Inventory.

## Inventory review

Dashboard commit 8d5af41 was pushed and verified on main. Updated app/components/inventory.py, app/components/suggestions.py, app/components/visuals.css and app/services/inventory.py. Stock shortcuts replace current filters, expiry alerts sort by date, and the adjustment dialog checks the proposed balance and reason. Catalogue filters reuse authorized rows. Updated docs/GUIDE.md, tests/test_inventory.py, tests/test_foundation.py and tests/browser_smoke.py.

With TEMP and TMP under .venv, ran `.\.venv\Scripts\python.exe -m pytest -q --tb=short tests/test_inventory.py tests/test_foundation.py`. One test tried to submit a disabled button before rerendering the dialog. Updated the test to verify the enabled state after preview. Then `.\.venv\Scripts\python.exe -m pytest -q --tb=short` passed all 98 tests with 12 upstream Prophet warnings. With `$env:PYTHONPATH=(Resolve-Path .venv/browser-tools).Path`, `.\.venv\Scripts\python.exe tests/browser_smoke.py` passed in Chrome 159, including a synthetic delivery and all 11 layouts at widths 1366 and 390.

No numbered prompt remains. Inventory publication and moving to Sales entry await approval.

## Interface update across all pages

Updated app/main.py and app/components/{shell.py,visuals.css,analytics.py,sales.py,customers.py,churn.py,forecast.py,insights.py,reports.py,administration.py}. Sign-in and all eleven pages use the existing theme palettes. Shared headers, filter panels, responsive tabs, checkout labels, ledger totals and summary cards changed. No service, schema or model changes.

Updated tests/browser_smoke.py and tests/test_customers.py. With TEMP and TMP under .venv, the first run of `.\.venv\Scripts\python.exe -m pytest -q --tb=short` exposed a duplicate container key in two ledger tests. Separated bill and account summaries. Ran `.\.venv\Scripts\python.exe -m pytest -q --failed-first --tb=short` with 98 passing tests and 12 upstream Prophet warnings. With `$env:PYTHONPATH=(Resolve-Path .venv/browser-tools).Path`, `.\.venv\Scripts\python.exe tests/browser_smoke.py` passed in Chrome 159 with isolated data at 1366 and 390 pixels. No numbered prompt remains. Inventory and this interface update await GitHub publication approval.

## Field focus appearance

Updated app/components/shell.py and app/components/visuals.css to use native field borders and theme-aware keyboard outlines. Added checks in tests/browser_smoke.py for Username and Password across Default, White and Black. With TEMP and TMP under .venv and `$env:PYTHONPATH=(Resolve-Path .venv/browser-tools).Path`, ran `.\.venv\Scripts\python.exe tests/browser_smoke.py`. Chrome 159 passed keyboard navigation and all 11 page layouts at 1366 and 390 pixels. No numbered prompt remains. Publication awaits approval.

## Final shop checks

Updated tests/test_integration.py, tests/browser_smoke.py and docs/INTEGRATION.md. Ran the following from the project root with TEMP and TMP under .venv and the project venv interpreter.

- `python -m pytest -q --tb=short tests/test_integration.py::test_busy_shop_reconciliation` passed on the disposable 100-invoice shop.
- `python -m pytest -q --tb=short` passed 99 tests with 12 upstream Prophet warnings.
- With PYTHONPATH set to .venv/browser-tools, `python tests/browser_smoke.py` passed on Chrome 159. Additional temporary browser checks and their limitations are in docs/INTEGRATION.md.
- `python -m pip check` and `python -m app.db.audit` reported no issues. The historical evaluation was repeated without publishing models. One authorized self-addressed contact notification was confirmed in the inbox.

No numbered prompt remains. Live accuracy awaits later outcomes. Physical phone, screen reader and uncoached usability checks remain unverified. GitHub publication awaits approval.
