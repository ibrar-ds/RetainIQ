# Design decisions

The final PDF governs behavior. The HTML prototype governs appearance. The DOCX, README, file tree, diagrams, UX image and viva notes provide supporting evidence. These are implementation proposals where sources disagree. Supervisor confirmation is outstanding for those interpretations.

## Access and navigation

Section 4.8 and the HTML list eleven authenticated pages. Login is a separate entry screen. Admin can use all pages. Enforce authorization in services before querying data, including exports and cached responses.

| Page | Staff access | Admin additions |
| --- | --- | --- |
| Dashboard | Units, stock alerts, best sellers by quantity and expected demand | Revenue, orders, average value, new customers and risk |
| Inventory | Manage products and stock, see selling price | Read and set cost |
| Sales entry | Current bill, minimal customer match or creation, payment, CSV upload | Review historical bills |
| Revenue | Denied | Period comparisons |
| Churn risk | Denied | SHAP, exposure, suggestions and refresh |
| Customers and bills | Denied | History, ledger, payments and blocking |
| Forecast | Units and product direction | Revenue and refresh |
| Inventory insights | Reorder, cover, movers and dead stock | Revenue-based ABC |
| Reports | Denied | Filtered downloads |
| Users and settings | Denied | Roles, settings, audit and backup |
| Help Center | Guide, FAQ, About and Contact | Same |

- FR-02 restricts customer and financial data. FR-06, the sale sequence and section 4.8 require checkout. Permit an exact customer match with minimal confirmation and current bill selling prices, total, amount paid and balance. Clear after sale. Deny browsing, prior balances, recent bills and account details. Reject blocked matches without disclosing history. Retain anonymized historic totals.
- Section 4.8 labels Dashboard Admin but describes Staff quantities. Use separate projections as in the HTML. The use case diagram includes Staff CSV and groups ABC with insights. Permit validated, audited CSV submission under FR-07 with counts and row errors only. Keep ABC Admin-only because it reveals revenue ranking under FR-02 and the README. Confirm CSV access and ABC scope before release.
- Follow the HTML sidebar order, headings, segmented filters, summary cards, tables, search and block controls. Use the UX image for spacing and hierarchy. Omit unrelated purchases and integrations, demo role switch and hardcoded figures. Use local assets and accessible labels.

## Data and computation

- Section 4.10 and the file tree mention CSV. The supplied source is online_retail_II.xlsx. Stream both sheets via openpyxl into pandas partitions on D. Keep the section 4.7 import separate with invoice, date, customer code, name, phone, location, product, quantity, price and paid. Reconcile historic imports separately from live stock movements.
- Section 1.5 sets 9 December 2011 and GBP for demo data. Derive categories from descriptions with an unknown fallback. Label simulated stock, reorder limits, lead times and costs with reproducible rules. FR-03 overrides README cost exclusion. No profit claims.
- Use the detailed ER diagram plus normalized categories, model versions and migrations. Sales are invoice headers. Store integer pence and immutable line prices. Derive outstanding balance from totals less payments. Separate net sales from receipts. Commit bill, lines, payment, stock movements and audit atomically. FR-04 deactivation preserves history despite the delete label in section 4.8.
- Section 4.4.1 says before cutoff while prompt 11 includes T. Define T as close of business. Features include that day, labels use the following 90 days by default, including day 90. Drop incomplete windows and prevent training labels extending into validation. Justify horizon from purchase gaps.
- Section 4.4.3 gives safety stock = z × daily demand standard deviation × √lead days. Reorder point = daily demand × lead days + safety stock. Proposed minimum replenishment = max(0, ceiling(point − stock)). Cover = stock / forecast daily demand. Flag high risk below lead time. Distinguish unknown stock and zero demand. Use cumulative revenue near 80%, next 15% and remainder for ABC. Critical at zero and Low up to reorder level are proposed thresholds. Document fast-mover and trend windows before evaluation.
- Only Admin refresh runs inference from compatible saved models. Store version, cutoff and outputs. On failure preserve prior results with a stale warning. Predictions are advisory. No automated contact, pricing or orders. The offline contact form saves locally and reports that status.
