# Evaluation and viva practice

## Historical evidence

These results summarize the recorded workbook runs. The small synthetic demonstration checks application behavior. It cannot estimate prediction quality.

**Churn.** The target is no qualifying purchase in the next 90 days. Across four temporal validation folds, logistic regression achieved mean PR-AUC 0.8053 versus 0.8027 for XGBoost and 0.7984 for random forest. The small difference does not establish statistical superiority. The held-out 9 September 2011 cutoff included 5,281 buyers, of whom 56.64% were inactive in the outcome window. At threshold 0.50, precision was 0.7281, recall 0.8372, F1 0.7788 and accuracy 0.7307. ROC-AUC was 0.7962, PR-AUC 0.8152 and Brier score 0.1811. Of the flagged customers, 935 returned anyway. The model missed 487 inactive buyers. Check high-score calibration before using probabilities for spending decisions. See the [training report](CHURN_TRAINING.md).

**Forecasting.** The three rolling origins were 9 September, 9 October and 8 November 2011. Selection minimized mean absolute daily error. XGBoost achieved £12,815.94 for revenue and 6,207.52 units for total quantity. Prophet achieved 151.31 units for product demand. Weekly naive had the lowest sMAPE across these targets. The same windows informed selection, so independent performance is unknown. See the [baseline comparison](FORECAST.md).

**Operational limits.** This is a local SQLite application for a trusted device. Test backups before relying on them. Historical payment details, personal contacts, costs and real opening stock cannot be inferred from workbook sales. Simulated stock is optional. Monitor changes in buyer behavior and re-evaluate on later periods before applying historical conclusions to a live shop. No measured financial uplift or user satisfaction is claimed. See [integration evidence](INTEGRATION.md).

## Historical model audit · 24 December 2026

Rebuilding the five development cohorts from the local retail partitions reproduced the saved features and labels. Each training label window ended before the next validation cutoff. Each fold fitted its own imputer and, for logistic regression, scaler. The review found no future-data leakage in these paths. It did not independently verify the original data collection process.

### Churn risk bands

The table uses the existing dashboard thresholds on the 5,281 buyers in the September holdout. The 0.50 decision threshold used for accuracy is separate from these bands.

| Band | Buyers | Mean predicted risk | Inactive within 90 days | Observed rate |
| --- | ---: | ---: | ---: | ---: |
| Low | 1,399 | 20.80% | 297 | 21.23% |
| Medium | 1,504 | 55.79% | 800 | 53.19% |
| High | 2,378 | 84.69% | 1,894 | 79.65% |

High-band risk was overestimated by 5.04 percentage points. Use the ranking to prioritize review. Validate any probability adjustment on later periods and keep the existing test set out of tuning. Predicting the training inactivity rate for everyone gave a Brier score of 0.2477, compared with 0.1811 for logistic regression. Lower is better.

Random forest showed the largest drop in mean average precision from training (0.9689) to chronological validation (0.7984). This suggests possible overfitting. Seasonal changes and different inactivity rates also affect the comparison. Logistic regression validation scores ranged from 0.6235 to 0.8816, so the mean alone hides meaningful variation.

### Forecast stability

The replay reproduced the reported mean errors and all seven 30-day series. Each backtest ranked products using only past sales. The weekly baseline repeats the previous seven days.

| Target | Selected model | Reduction in mean absolute error vs weekly baseline | Windows with lower error |
| --- | --- | ---: | ---: |
| Revenue | XGBoost | 9.29% | 2 of 3 |
| Total units | XGBoost | 14.35% | 2 of 3 |
| Individual products | Prophet | 28.62% | 3 of 3 on average across products |

These percentages measure reductions in error. The weekly baseline had lower sMAPE on every target. The same three windows determined model selection. Freeze the methods before evaluating a new complete 30-day window. Avoid using forecast quantities for automatic purchasing.

## Offline candidate comparison

Run `python -m app.ml.compare_models` with the project environment after building the 90-day churn cohorts and importing the workbook into SQLite. It reads local data and prints aggregate results. It does not publish or save models.

Churn results average the same four development folds. The original September holdout was excluded from this experiment. Accuracy and recall use a threshold of 0.50. Higher PR-AUC indicates better ranking. Lower Brier scores indicate smaller squared probability errors.

| Logistic regression | PR-AUC | Accuracy | Recall | Brier |
| --- | ---: | ---: | ---: | ---: |
| Current | 0.8053 | 70.35% | 73.88% | 0.2041 |
| Signed log, balanced | 0.8123 | 69.57% | 70.17% | 0.1994 |
| Signed log, natural | 0.8123 | 70.08% | 73.95% | 0.1973 |
| Natural with rolling calibration | 0.8123 | 68.27% | 75.62% | 0.2075 |

The candidates compress each feature using sign(x) times log(1 + |x|) and use stronger regularization (C = 0.1). Natural weighting keeps the original class frequencies. The calibrator uses only earlier out-of-fold scores, falling back to the natural model in the first period. The natural model merits prospective testing. Additional calibration increased average error.

Forecast comparisons use six consecutive 30-day windows with origins from 11 June through 8 November 2011. These include the three original selection periods. The blend averages the current method and the weekly baseline equally. Each period has equal weight.

| Daily mean absolute error | Current | Weekly baseline | Blend |
| --- | ---: | ---: | ---: |
| Revenue (GBP) | 10,184.59 | 11,805.64 | 10,352.19 |
| Total units | 5,344.16 | 6,168.99 | 5,299.69 |
| Individual product units | 127.94 | 206.33 | 155.13 |

The blend reduced total unit error by 0.83% but increased revenue and product errors. Keep the current application models pending evaluation on new outcomes. These exploratory results do not establish performance on a live shop.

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
