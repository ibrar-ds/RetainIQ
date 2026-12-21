# Offline churn training

Use the project Python 3.11 environment and the two private Step 04 partitions. Rebuild [development features](CHURN_FEATURES.md) whenever the source changes. The trainer checks the schedule, schema and counts but cannot detect every edit to historical transactions.

~~~powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-ml.txt
.\.venv\Scripts\python.exe -m app.ml.build_features --horizon 90
.\.venv\Scripts\python.exe -m app.ml.train_churn --horizon 90
~~~

Each run creates a new local models/churn/h90/<UTC run ID> directory. The report includes the ordered feature names, input type, software versions, training schedule, seed and metrics. Review the JSON in [Notebook 03](../notebooks/03_train_churn.ipynb). Only load pipeline.joblib from a trusted local run. Use matrix(table) to enforce predictor order before predict_proba, with column 1 for inactivity. Keep private artifacts and notebook outputs out of Git.

## Selection protocol

Before validation we chose mean average precision (PR-AUC with stepwise integration) across four equally weighted chronological periods. This measures ranking of inactive buyers across thresholds. Exact ties favor logistic regression, then random forest. All fits use seed 42 and inverse-frequency training weights. Fit medians on each training set and standardize only for logistic regression. Validation and final test rows keep their natural class frequencies. Reject single-class development cohorts. For single-class evaluation report both ranking scores as unavailable.

## Historical results

| Model | Mean PR-AUC | ROC-AUC | Precision | Recall | F1 | Accuracy | Brier |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Logistic regression | 0.8053 | 0.7761 | 0.7712 | 0.7388 | 0.7459 | 0.7035 | 0.2041 |
| Random forest | 0.7984 | 0.7684 | 0.7587 | 0.7514 | 0.7424 | 0.7004 | 0.1985 |
| XGBoost | 0.8027 | 0.7719 | 0.7607 | 0.7516 | 0.7439 | 0.7001 | 0.2005 |

Refit logistic regression on 20,094 buyer-date rows. The 9 September 2011 test cutoff covers purchases through 8 December 2011 for labels. Of 5,281 buyers, 56.64% had no qualifying purchase in that window. At a fixed 0.50 threshold the model achieved precision 0.7281, recall 0.8372, F1 0.7788 and accuracy 0.7307. ROC-AUC was 0.7962, PR-AUC 0.8152 and Brier score 0.1811.

| Actual outcome | Predicted retained | Predicted inactive |
| --- | ---: | ---: |
| Retained | 1355 | 935 |
| Inactive | 487 | 2504 |

Random forest had lower average validation probability error. Logistic regression led on ranking by a small margin. In the highest test probability bin, mean predicted risk was 93.3% and observed inactivity was 88.0%. Treat probabilities as estimates. The threshold was fixed before testing. Do not tune against this period. Repeat buyers can appear at multiple dates and performance varies by season. Live shop performance remains unknown.
