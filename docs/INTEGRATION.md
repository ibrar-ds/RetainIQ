# Integration and interface review

## Workbook performance

On the local SQLite workbook with 1,038,818 item rows, the following are medians of three calls in one process per revision. The database was opened read-only. Measurements include fetching the rows and exclude browser rendering, login and file generation. The full returned results had matching digests before and after the changes.

| Admin operation | Wall time before | Wall time after | CPU time before | CPU time after |
| --- | ---: | ---: | ---: | ---: |
| Sales report, all dates | 0.860 s | 0.340 s | 0.828 s | 0.344 s |
| Inventory Insights history through 2011-12-09 | 1.314 s | 0.633 s | 1.250 s | 0.609 s |

Sales totals now group lines by invoice before grouping by day. Inventory history uses the product and time index to locate the first and last positive sale through the selected date. Returns still affect net value.

With Compare periods off, Dashboard and Revenue request only the current snapshot. For Year on 2011-12-09, one snapshot took 0.511 s versus 0.801 s for both in the updated version. This comparison excludes other page queries. The benchmark process peaked at about 58 MiB in both runs. This figure excludes the Streamlit server and ML workloads.

### Separate startup and model checks

The isolated Streamlit server first answered the health probe after 1.83 s with 250 ms polling. This measures server readiness before login. Across the eleven synthetic AppTest pages, first renders took 0.142 to 0.535 s and median reruns took 0.016 to 0.046 s. Small-shop reruns varied in both directions.

In one offline workbook run, generating churn features for 5,878 customers took 0.635 s. Scoring and explaining them took 0.009 s with a logistic model fitted in memory before timing. Preparing forecast history took 4.923 s. Predicting seven series took 2.116 s using Prophet for products and XGBoost for the other series. These measurements exclude backtesting and publication. Forecast history preparation is a candidate for further profiling.

### Forecast history follow-up

Offline training and model comparisons now use the same SQLite loader. It reads sales in one pass, includes refunds in net revenue, and counts only positive units as demand. Training uses the selected cutoff. Model comparisons use the complete workbook. Forecast page navigation still reads published results.

On the same read-only workbook snapshot, three alternating runs of the previous comparison loader and the new loader took median times of 2.93 s and 2.55 s respectively. The earlier 4.923 s observation was a separate run. In separate fresh Python processes the peak working set decreased from 233.1 to 139.6 MiB. Each process loaded the same libraries. These measurements cover preparing daily data only.

The start date, daily revenue, unit totals and per-product arrays matched by digest across all runs, including a separate check with an explicit 2011-12-09 cutoff. The synthetic regression in tests/test_forecast.py covers out-of-order lines, source isolation, refunds, missing days and sales after the cutoff.

## What the timings measure

Windows build 26200, Intel Core i7-1355U, Python 3.11.9, Streamlit 1.68.0. Run the integration test with pytest -s to print timings. Each row starts a fresh authenticated AppTest session on that page in the same Python process, then reruns the default view five times. The first column includes session setup within AppTest. It excludes package installation, browser startup and interactive login. Imports and the connection pool can be warm across pages. This is a small synthetic shop with a live sale, a model fixture and a published forecast. Workbook views open without real history. These figures cannot predict full production latency.

| Page | First render (s) | Median of five reruns (s) | Comparison with the HTML mockup and UX image |
| --- | ---: | ---: | --- |
| Dashboard | 0.855 | 0.040 | Metric cards, time controls and stock summary. Shortcuts carry the source to Forecast and Insights, plus Admin churn. |
| Inventory | 0.287 | 0.065 | Add form, search, category and status controls. Live catalogue only. |
| Sales entry | 0.192 | 0.021 | Customer, cart, payment and receipt. No-stock shortcut opens Inventory. |
| Revenue | 0.151 | 0.023 | Admin period comparison, metric cards and chart choices. |
| Churn risk | 0.171 | 0.020 | Refresh, band cards, search, exposure and explanations. Missing models show instructions. |
| Customers and bills | 0.193 | 0.025 | Search, ledger, bill list and block controls. Empty search suggests checking the source. |
| Forecast | 0.141 | 0.014 | Estimates, history and product direction. Staff projection removes financial data and model identifiers and methods. |
| Inventory insights | 0.136 | 0.020 | Reorder targets, movers and idle stock. Admin value groups remain separate. |
| Reports | 0.136 | 0.015 | Filtered previews plus two downloads. |
| Users and settings | 0.147 | 0.036 | Accounts, preferences, activity and backups organized into tabs. |
| Help Center | 0.177 | 0.020 | Guide, questions, About and Contact use tabs for narrow layouts. |

The local HTML defines the page order and role differences. The UX image informs sidebar hierarchy, summary cards and narrow layouts. The toolbar offers Default (navy), White and Black. The local theme script uses Streamlit 1.68 toolbar controls to synchronize the native plot and grid palettes. Rerun the browser checks after Streamlit upgrades. The prototype's role switch, hardcoded results and unrelated shop integrations are excluded. Real authorization controls the sidebar and service queries.

All small-shop warm medians met the proposed three-second target. In an additional read-only check on 4,932 workbook products, the inventory history and estimation calculation took 3.456 seconds initially and a median 1.449 seconds over five more runs. Category grouping took 0.046 and 0.006 seconds respectively. These two checks measure computation only. A bounded cache holds category classifications for up to 8,192 description strings. Session authorization, money, customer data and stock results are queried afresh.

## Functional evidence

| Requirement | Test evidence |
| --- | --- |
| FR-01 | test_auth covers login, expiry, hashing and logout. |
| FR-02 | test_auth, test_forecast, test_reports and test_insights exercise Staff denial and filtered responses. |
| FR-03 | test_inventory covers saved fields and cost privacy. |
| FR-04 | test_inventory covers deactivation and retained sales. |
| FR-05 | test_inventory checks low and critical stock boundaries. |
| FR-06 | test_shop_journey reconciles a two-line £30 Staff sale with £20 paid and £10 later settled. |
| FR-07 | test_sales checks CSV validation and replay. |
| FR-08 | test_sales covers invalid carts, blocked accounts, rollback and a last-unit race. |
| FR-09 | test_analytics_dashboard covers period, source and category filters. |
| FR-10 | test_periods_and_csv checks £120 vs £100 and undefined percentage change. |
| FR-11 | test_churn_page checks unrounded probability thresholds and stale results. |
| FR-12 | test_shap_and_stale_snapshot checks each signed contribution and probability reconstruction. |
| FR-13 | test_churn_page verifies exposure, annual boundaries and blocked identities. |
| FR-14 | test_customers covers payments, searches, blocked identities and role restrictions. |
| FR-15 | test_forecast covers dates, method selection, failed publication and quantity-only Staff access. |
| FR-16 | test_insights checks days of cover, safety stock, reorders, ABC and inactivity boundaries. |
| FR-17 | test_reports reopens CSV and Excel files for all six reports. |
| FR-18 | test_admin checks persisted settings, audit, last Admin protection and isolated restore. |
| FR-19 | test_admin checks Staff contact validation and mocked mail. test_foundation opens the Admin guide. |

## Quality evidence and remaining checks

- Reliability and security. The end-to-end test checks a blocked sale, role projections, saved forecasts, local messages, restore integrity and session removal. Contact delivery is isolated. No real mail is sent.
- Explainability. Churn contributions reconcile in automated tests. Forecast views distinguish estimates and describe the method for Admin. Product demand and model accuracy remain subject to the limitations in the forecasting and churn guides.
- Browser usability. Chrome 159.0.8154.110 checked login by Enter, Tab between navigation buttons, activation by Enter, all eleven Admin headings, page-level horizontal overflow at widths 1366 and 390, and sign-out. Staff controls are checked in AppTest. The mobile check resizes the viewport after desktop navigation.

### Shop and browser verification, 25 December 2026

The disposable shop test in tests/test_integration.py creates 50 products and 30 customers. It posts 100 two-line invoices, retries selected transactions, settles 25 bills, and attempts a sale with insufficient stock. It checks every customer balance and stock count, report totals, Staff restrictions and a reopened backup.

| Reconciled result | Expected and observed |
| --- | ---: |
| Units sold | 300 |
| Net sales | £900.00 |
| Payments | £562.50 |
| Outstanding | £337.50 |
| Out of stock / low / normal | 10 / 10 / 30 |

Chrome touch emulation covered theme selection, the CSV date shortcut and chart labels at 320, 390 and 683 CSS pixels. Keyboard-only sign-in is part of the browser test. Separate local checks completed product entry using the keyboard and followed a new customer sale through to £3.50 in Revenue. At native 200% browser zoom the Dashboard showed no page-level horizontal overflow. An earlier attempt using CSS magnification placed a dropdown outside the viewport. The browser zoom test used a temporary profile and verified the viewport scale.

One local run used a disposable database populated with the historical workbook tables needed by the views, including 1,038,818 lines. From login submission to the first Dashboard chart took 1.63 s. From navigation click to the first Revenue chart took 0.31 s and to the Reports preview took 0.46 s. These are individual observations with a running server. They exclude preparation and do not measure all charts finishing.

A separate, one-time notification through the configured Gmail account was verified in its own inbox. Automated tests continue to run offline with mail isolated.

The historical churn holdout and 84 forecast validation results reproduced the published metrics in [Evaluation](EVALUATION.md). Accuracy on a live shop requires recorded outcomes after the prediction cutoff. Recheck churn after 90 observed days and forecasts after 30 complete days, retaining the original dated predictions.

Manual follow-up remains for an uncoached first-time operator, physical phone interaction and focus order with a screen reader. Emulation and scripted journeys do not establish accessibility conformance.

## Repeat the checks

Run from the project root with the development dependencies installed. Browser checks additionally use Chrome and Playwright installed in an isolated test folder.

~~~powershell
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m pytest -q --tb=short
.\.venv\Scripts\python.exe -m pytest tests/test_integration.py -q -s
.\.venv\Scripts\python.exe -m pip install --target .venv\browser-tools playwright==1.66.1
$env:PYTHONPATH=(Resolve-Path .venv/browser-tools).Path
.\.venv\Scripts\python.exe tests/browser_smoke.py
~~~
