# Acceptance plan

Each row was checked against section 2.2.1 of Final version of RetainIQ_FYP-I_Proposal.pdf. Page numbers are printed pages. See [integration evidence](INTEGRATION.md) for executed checks, timings and remaining manual work. See [decisions](DECISIONS.md) for proposed interpretations.

| ID | Page | Step / module | Planned pytest case | Pass condition |
| --- | --- | --- | --- | --- |
| FR-01 | 4 | 06 auth | test_login | Both roles sign in by username and password. Verify bcrypt storage, bad password denial and logout. |
| FR-02 | 4 | 06 auth | test_roles | Test routes and direct calls for both roles. Deny Staff cost, accounts, financial analytics, risk, reports and administration even after switching sessions. |
| FR-03 | 4 | 07 inventory | test_create | Round-trip code, name, category, brand, barcode, unit, selling price, opening stock, reorder level, lead time, shelf, supplier, expiry and notes. Only Admin reads or sets cost. |
| FR-04 | 4 | 07 inventory | test_lifecycle | Edit and find by code, name, category and stock status. Deactivate and preserve old bills while denying new sales. |
| FR-05 | 4 | 07 inventory | test_alert | For reorder level 5 verify 6 normal, 5 low and 0 critical under the proposed rule. |
| FR-06 | 4 | 08 sales | test_sale | Find or create a customer, sell two lines totalling £30, record £20 and method, decrement both stocks once and carry £10 to the ledger. |
| FR-07 | 4 | 08 imports | test_csv | Import section 4.7 columns, preserve leading zeros, reject missing columns and prevent duplicate imports. |
| FR-08 | 4 | 07–08 validation | test_invalid | Reject negative stock, nonpositive quantity, overselling, missing fields and blocked customers without partial writes. |
| FR-09 | 4 | 10 analytics | test_dashboard | Verify Admin revenue, orders, average order value and first-time customers for today, week, month and year with category, chart selection and prior period against known bills. |
| FR-10 | 5 | 10 analytics | test_delta | Chart current £120 against previous £100 and show +£20 and +20%. Zero denominator shows unavailable. |
| FR-11 | 5 | 11–13 predict | test_bands | Score eligible customers. Probabilities 0.399, 0.40, 0.70 and 0.701 give Low, Medium, Medium and High before rounding. |
| FR-12 | 5 | 13 explain | test_shap | Selected customer has signed SHAP drivers. Base plus contributions matches versioned model output within documented tolerance and units. |
| FR-13 | 5 | 13 predict | test_exposure | At 70% risk and £1,200 trailing 12-month spend show £840 estimated exposure. Older sales contribute zero. |
| FR-14 | 5 | 09 customers | test_ledger | Admin searches by name, code and phone, ranks by period, sees all bills and payments, settles balances and blocks or unblocks with reason. Only the blocked list exposes blocked identities. |
| FR-15 | 5 | 14 forecast | test_refresh | Admin refresh saves 30 future dates and rising and falling products. Staff receives quantities only. Reruns preserve outputs. |
| FR-16 | 5 | 15 insights | test_stock | Check reorder units, cover, fast movers and ABC by hand. With stock check 89 versus 90 days since sale and zero demand. |
| FR-17 | 5 | 16 reports | test_exports | Reopen CSV and Excel for sales, customer ledger, unpaid bills, inventory, churn and forecast. Verify date filters and deny Staff. |
| FR-18 | 5 | 17 settings | test_admin | Manage users and roles, persist churn horizon, low-stock limit, lead time and app date across restart, inspect activity log and restore downloaded backup in isolation. |
| FR-19 | 5 | 17 help | test_help | Both roles open quick guide, FAQ, About us and Contact. Reject incomplete forms and acknowledge valid local submissions accurately. |

## Quality checks from section 2.2.2, page 5

| Attribute | Module | Planned check and pass condition |
| --- | --- | --- |
| Performance | analytics, predict | Time five warm loads per page on documented Windows hardware. Proposed median target ≤3 seconds. Check cached reads, stored outputs and zero training calls. Record cold times separately. |
| Usability | pages | Observe an untrained Admin add a product, save a bill and find revenue without coaching. |
| Security | auth, audit | Inspect hashes and activity events. Attempt forbidden reads, malformed uploads and invalid writes. Verify sensitive values stay out of logs and Staff responses. |
| Reliability | db, sales | Force failure after first stock write and verify rollback. Run the [read-only audit](RESTORE.md#check-an-initialized-shop-or-backup) on an isolated backup and reconcile balances and stock. See test_database.py and test_admin.py. |
| Maintainability | repository | Review Git history, README, documented functions and service separation. Run pytest in a fresh checkout. |
| Explainability | predict, forecast | Every prediction has an estimate label and explanation. Check churn drivers and forecast method, horizon and limitations. |
| Portability | app/main.py | Launch locally on Windows from a new path offline after setup with synthetic data. |

## Research and data checks

Section 2.2.3 has no separate list in extracted PDF text. Use sections 1.3, 1.5, 2.2.4 and 4.4.

- Reconcile both sheets to counts and totals. Audit duplicates, C invoices, returns, nonpositive prices or quantities and missing IDs. Keep valid anonymous sales in totals and exclude them from churn. Deliver a data dictionary, quality report and reproducible simulation rules.
- Compare Logistic Regression, Random Forest and XGBoost chronologically with training-only preprocessing and balancing. Declare selection metric before validation. Report precision, recall, F1, ROC-AUC, PR-AUC, confusion matrix, calibration and supporting accuracy on held-out data. Review global and individual SHAP.
- Compare naive, seasonal naive, Prophet and lagged XGBoost on identical rolling origins for daily revenue, units and top products. Report MAE, RMSE and sMAPE with a zero rule. Retain a baseline if stronger.

## FR-11 feature preparation

Step 11 uses app/ml/features.py and app/ml/build_features.py. The tests in tests/test_churn_features.py cover label boundaries, returns, anonymous sales, incomplete observation, future independence and chronological separation. Notebook 02 checks development counts. Model scoring and risk bands remain pending.

## FR-11 offline model selection

app/ml/train_churn.py compares three classifiers on four chronological folds. tests/test_train_churn.py checks synthetic end-to-end training, reload parity, feature schema, single-class handling and split integrity. See docs/CHURN_TRAINING.md and Notebook 03 for measured results. Live scoring and explanations remain pending.

## FR-11 through FR-13 delivered

app/services/churn.py, app/ml/churn_score.py and app/components/churn.py implement Admin refresh, persisted estimates, linear SHAP explanations and GBP exposure. tests/test_churn_page.py verifies boundaries, spend windows, SHAP alignment, hidden identities, permissions, refresh failures and reruns. tests/test_foundation.py verifies the empty page. See docs/CHURN_RISK.md for limitations.

## FR-15 delivered

app/ml/forecasting.py and app/ml/train_forecast.py implement rolling evaluation and offline estimates. app/services/forecast.py and app/components/forecast.py provide versioned refresh and role-specific results. tests/test_forecast.py covers calendar gaps, zero handling, cutoff isolation, reproducibility, role restrictions and failed refresh. tests/test_foundation.py verifies the empty state.

## FR-16 delivered

app/services/insights.py and app/components/insights.py provide role-specific planning. tests/test_insights.py checks exact thresholds, ABC boundaries, fresh and stale forecasts, missing inputs, simulation and Staff data isolation. tests/test_foundation.py verifies Admin navigation. See docs/INVENTORY_INSIGHTS.md for definitions.

## FR-17 delivered

app/components/reports.py and app/services/reports.py provide Admin previews and deferred downloads. tests/test_reports.py reopens the six exports in both formats and checks identifiers, amounts, text safety, role restrictions and expired access after logout. tests/test_foundation.py verifies navigation and download controls.

## FR-18 and FR-19 delivered

app/services/admin.py enforces account management, settings, backup and contact permissions. app/components/administration.py provides the Admin console and Help Center. tests/test_admin.py verifies restart persistence, last Admin protection, invalid inputs, revoked sessions, freshness, isolated backup restoration and local contact validation. tests/test_foundation.py covers page navigation. See docs/RESTORE.md for recovery instructions.
