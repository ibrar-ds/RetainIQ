# Evaluation and viva practice

## Historical evidence

These results summarize the recorded workbook runs. The small synthetic demonstration checks application behavior. It cannot estimate prediction quality.

**Churn.** The target is no qualifying purchase in the next 90 days. Across four temporal validation folds, logistic regression achieved mean PR-AUC 0.8053 versus 0.8027 for XGBoost and 0.7984 for random forest. The small difference does not establish statistical superiority. The held-out 9 September 2011 cutoff included 5,281 buyers, of whom 56.64% were inactive in the outcome window. At threshold 0.50, precision was 0.7281, recall 0.8372, F1 0.7788 and accuracy 0.7307. ROC-AUC was 0.7962, PR-AUC 0.8152 and Brier score 0.1811. Of the flagged customers, 935 returned anyway. The model missed 487 inactive buyers. Check high-score calibration before using probabilities for spending decisions. See the [training report](CHURN_TRAINING.md).

**Forecasting.** The three rolling origins were 9 September, 9 October and 8 November 2011. Selection minimized mean absolute daily error. XGBoost achieved £12,815.94 for revenue and 6,207.52 units for total quantity. Prophet achieved 151.31 units for product demand. Weekly naive had the lowest sMAPE across these targets. The same windows informed selection, so independent performance is unknown. See the [baseline comparison](FORECAST.md).

**Operational limits.** This is a local SQLite application for a trusted device. Test backups before relying on them. Historical payment details, personal contacts, costs and real opening stock cannot be inferred from workbook sales. Simulated stock is optional. Monitor changes in buyer behavior and re-evaluate on later periods before applying historical conclusions to a live shop. No measured financial uplift or user satisfaction is claimed. See [integration evidence](INTEGRATION.md).

## Viva questions

| Module and question | Answer |
| --- | --- |
| Dashboard — Why does an imported buyer disappear? | Check source and date. Live shop, workbook and CSV history use separate records. |
| Inventory — Why store movements? | A stock count gives the current quantity. Movements explain when and why it changed. |
| Sales — What if two staff sell the last unit? | A write transaction rechecks stock. A failed checkout rolls back the related changes. |
| Revenue — Why use integer pence? | Pence allow exact addition and comparison of posted amounts. |
| Ledger — Why show Unknown? | A missing payment history supports neither a zero balance nor a debt claim. |
| Churn — How is leakage controlled? | Features use information available by the cutoff. Subsequent purchases determine labels. SHAP values describe contributions to a prediction and cannot prove causation. |
| Forecast — Why compare with weekly naive? | A repeated weekday pattern can explain much of retail demand. The baseline quantifies the benefit of extra complexity. |
| Insights — Why review a reorder suggestion? | Lead times, sales windows and stock estimates are assumptions. A stockout can hide demand. |
| Reports — Why check permissions again? | An export is an independent disclosure of data. Service checks protect it even if the page is bypassed. |
| Accounts — Why keep authorization in services? | A session can expire or lose privileges while its page remains open. |
| Help — What happens if SMTP fails? | The Admin can read the saved message locally. Email is an optional notification. |
