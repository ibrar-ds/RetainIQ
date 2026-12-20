# Local architecture and delivery

Run Python 3.11 locally. Streamlit app/main.py routes to pages and shared components. Plotly renders charts. Services authorize each request, validate inputs and own transactions. SQLAlchemy connects to SQLite with foreign keys, constraints and migrations. Invalidate relevant cached summaries after writes and isolate caches by role and filters.

Use pandas and NumPy for preparation. Keep shared features and training code in app/ml with notebooks for exploration and reproducible CLI runs. Save trusted local joblib models with versions and feature schema. Use scikit-learn, XGBoost, Prophet and SHAP offline. Pages read stored results. Missing models leave shop functions usable. Separate runtime, training and pytest dependencies.

See [acceptance checks](TRACEABILITY.md) and [design choices](DECISIONS.md). Step numbers match sibling prompt filenames. Live status belongs in [progress](../PROGRESS.md).

| Step | Deliverable | Verification before advancing |
| --- | --- | --- |
| 00 | D drive workspace and tracker | Reference inventory and tools |
| 01 | Git and virtual environment | Child root, Python isolation and ignore rules |
| 02 | Proposal and plan | Check IDs, pages, roles and prompt coverage |
| 03 | App foundation | Launch offline shell and smoke test navigation |
| 04 | Workbook and EDA | Reconcile both sheets and cleaning report |
| 05 | Database and import | Migrations, integrity and repeatable seed |
| 06 | Login and roles | Deny unauthorized service calls and stale sessions |
| 07 | Inventory | Validate movement totals and alert boundaries |
| 08 | Checkout and CSV | Last-unit race, rollback, duplicate request and historic import without live stock deductions |
| 09 | Customer ledger | Reconcile payments and test blocking |
| 10 | Dashboard and revenue | Compare fixture periods and Staff projection |
| 11 | Churn features | Verify RFM, gap trends, returns and cutoff boundaries |
| 12 | Train churn | Compare three models on temporal splits |
| 13 | SHAP and churn page | Verify contributions, thresholds and exposure |
| 14 | Forecast | Evaluate rolling origins and 30-day outputs |
| 15 | Inventory insights | Hand-check reorder, ABC and zero demand |
| 16 | Reports | Reopen both formats and check permissions |
| 17 | Settings, backup and help | Restore copy and protect last Admin |
| 18 | Integration and UI | Run full pytest suite, both role journeys and eleven-page visual review |
| 19 | Documentation and viva | Reproduce setup and synthetic demo from README |
| 20 | GitHub repository | Recheck access, URLs and history for the existing ibrar-ds/RetainIQ repository |
| 21 | Review, commit and push | Review staged paths, history and tests before separately authorized publication |
| 22 | Fresh clone and handover | Run setup, tests and demo without private files |
