# Daily forecasts

The Admin opens Forecast, chooses Workbook and presses Refresh Predictions. The button publishes an offline forecast and independently refreshes churn scores. A failure in either operation leaves its previous good snapshot available. Staff can review units and product direction only. Navigation and filters never train a model.

## Rebuild after sales change

Use the project root with the imported SQLite database. Select the same source on the page. Replace retail_ii with live for recorded shop sales. An empty shop has no forecast.

~~~powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-ml.txt
.\.venv\Scripts\python.exe -m app.ml.train_forecast --source retail_ii
~~~

[Notebook 04](../notebooks/04_forecast.ipynb) reads the latest completed report from the private models/forecast folder. The offline CLI saves versioned estimates, methods, package versions, input dates and backtests as JSON. SQLite stores published daily estimates and recent history by model version. A new invoice, changed cutoff, newer report or failed refresh signals stale data. Rebuild after in-place corrections because the invoice watermark cannot detect all edits.

## Evaluation protocol

Sum signed revenue in GBP and positive quantities sold per calendar day. Returns reduce revenue. Product demand counts units sold before returns. Missing days after the first observation count as zero, so incomplete imports can depress results. Each origin ranks the top five products by units in its previous 90 days including the origin. Rank again at the final cutoff. Direction compares the next 30 days with the previous 30, rounded to one decimal unit. The page displays up to 60 historical days.

Use expanding windows with at least 60 training days and up to three disjoint 30-day validation windows. Exclude the potentially incomplete last day from validation outcomes. Each origin uses a fixed seed of 42. Naive repeats yesterday, weekly naive repeats the latest week, Prophet fits trend and weekly seasonality, and XGBoost uses lags 1, 7, 14 and 28, prior 7 and 28 day means and weekday. Recursive predictions supply future lag inputs. Clip negative demand estimates to zero. For insufficient validation history use weekly naive from seven days onward and naive otherwise. Constant histories repeat the constant.

Select minimum mean daily absolute error per target, favoring baselines on ties. Average each window's metrics equally, giving each product and origin pair equal weight for product demand. sMAPE uses 200 times absolute error divided by the sum of absolute actual and predicted values. Two zeros contribute zero. No calibrated intervals are available.

## Workbook backtest

Origins were 9 September, 9 October and 8 November 2011. MAE and RMSE use GBP for revenue and units for quantities. These scores were used for selection. Independent test performance remains unknown.

| Target | Method | MAE | RMSE | sMAPE (%) |
| --- | --- | ---: | ---: | ---: |
| Revenue | Naive | 22630.36 | 28174.36 | 79.76 |
| Revenue | Weekly naive | 14128.59 | 19235.86 | 31.36 |
| Revenue | Prophet | 15536.39 | 20580.35 | 62.85 |
| Revenue | XGBoost | 12815.94 | 17985.04 | 57.76 |
| Units | Naive | 12255.81 | 14584.85 | 77.39 |
| Units | Weekly naive | 7247.94 | 10121.37 | 28.93 |
| Units | Prophet | 7535.88 | 9753.96 | 48.64 |
| Units | XGBoost | 6207.52 | 8320.84 | 52.24 |
| Products | Naive | 172.63 | 317.77 | 110.18 |
| Products | Weekly naive | 211.97 | 399.49 | 80.47 |
| Products | Prophet | 151.31 | 289.80 | 89.19 |
| Products | XGBoost | 155.21 | 320.30 | 93.96 |

XGBoost led on revenue and total units by MAE. Prophet led on products. Weekly naive had lower sMAPE for all three targets. Product errors were large and demand was intermittent. The final workbook day ends at 12:50 on 9 December 2011. The historical estimates run from 10 December 2011 to 8 January 2012 and may be affected by the partial day, holiday closures and unusual bulk orders. The five product forecasts and total units are estimated independently.
