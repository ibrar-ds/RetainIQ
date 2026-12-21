# Admin churn review

Open Churn risk as Admin. Select Workbook and press Refresh scores. Search for 14030 and open the explanation. Switch to Live shop to review current customers separately. Only identified, unblocked customers with a qualifying purchase are eligible. Historical CSV uploads lack the customer foreign keys used for predictions and are excluded.

The Workbook uses the two Step 04 partitions, the imported SQLite customer codes and the selected workbook date, initially 9 December 2011. Observations stop at 12:50. Live shop uses local today and recorded sale lines. Historical validation does not establish live accuracy.

## Refresh and privacy

Install requirements-ml.txt for refresh and keep the trusted Step 12 run under models/churn/h90. Only use files produced locally by the training command. Joblib files can execute code when loaded. Never replace them with downloads or customer uploads. Refresh reads the latest completed run and checks its metadata. This implementation supports the selected standardized logistic pipeline for a matching horizon, defaulting to 90 days. Other horizons use the corresponding hN training folder. The scoring date must follow the final training label window. A different model requires a matching explainer.

Refresh writes the model version, cutoff, probability, exposure and explanation atomically. A repeated refresh replaces just that source, version and date. Reads recheck permissions and current block status. Search, filtering and navigation read saved outputs. No fitting occurs here.

A newer invoice, model change, workbook partition change, live date change, customer block event or failed refresh can flag saved scores as stale. Block events conservatively invalidate both sources. After direct database edits, refresh manually. The previous snapshot stays available if scoring fails.

## Reading an estimate

Low is below 40%, Medium is 40% through 70%, High is above 70%, using unrounded probabilities. Exposure is probability times signed net spend over the preceding calendar year through the cutoff, rounded half up to pence. Refunds can make this negative. Exposure estimates possible impact and should stay separate from recorded losses.

For the selected logistic model, exact interventional linear SHAP uses the training means after median imputation. Standardization makes this reference zero. Each contribution is the standardized feature times its coefficient. The intercept plus contributions equals the decision score in log odds within 1e-8. Applying the logistic function recovers the predicted probability within 1e-10. Positive effects raise estimated risk. The seven largest effects are charted and the full individual breakdown is expandable.

Global importance averages absolute contributions across all currently visible eligible buyers before search and risk filters. Correlated predictors can share effects. A contribution cannot establish causation. Review suggestions manually. The app sends no messages.
