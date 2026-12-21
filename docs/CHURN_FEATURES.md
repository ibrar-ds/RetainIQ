# Customer churn features

Run the builder after preparing both Step 04 retail partitions. It reads the historical workbook data only. Live shop records stay separate.

## Population and label

Each row represents one identified buyer with at least one included qualifying purchase by the end of day T. The Step 04 churn_purchase flag defines qualifying sales. Returns alone cannot establish eligibility or retention. A buyer receives churn = 1 if no qualifying purchase falls in (T, T + horizon]. A later purchase can bring that buyer back into activity. This definition measures inactivity over a fixed period.

The workbook ends at 12:50 on 9 December 2011. We assume coverage through 8 December and reject incomplete follow-up. At 90 days the latest eligible cutoff is 9 September 2011. Only the date is reserved. The builder never constructs the test cohort. Inference uses inference(db, cutoff) with no label window.

## Predictors

Use only the ordered FEATURES list. Exclude customer_id, cutoff and churn. All amounts use GBP pence.

- Recency and tenure count days since the latest and first observed purchase. Frequency counts distinct purchase invoices. Monetary value sums signed included lines. Average order value and average basket units use gross purchase amounts and units per purchase invoice.
- Mean and last gaps use calendar days between purchases. Separate invoices on one day have a zero gap. Gap change compares the latest gap with the mean of preceding gaps. Keep insufficient history null and fit any imputation on each training fold alone.
- Recent and prior spending cover the last 90 days through T and the preceding 90 days. Change is recent minus prior. Trailing annual spending covers the preceding calendar year through T. These windows stay fixed when the label horizon changes. Early snapshots may have less than a year of history.
- Diversity counts distinct purchased stock codes and classified categories inferred from descriptions available by T. Categories are approximate.
- Return lines have negative quantities. Return rate divides these by all included customer lines. Refund value reverses their signed amounts. Cancellation lines count the cancellation flag and can overlap returns.

## Validation

Allow at least 180 calendar days of source history. Space snapshots by the larger of 30 days and horizon plus one day. Expand training across all earlier snapshots. Each training label closes before validation. Read only the files named by the manifest. Customers may recur across dates.

| Validation date | Training rows | Retained | Churn | Validation rows | Retained | Churn |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 2010-09-10 | 2821 | 1340 | 1481 | 3377 | 1942 | 1435 |
| 2010-12-10 | 6198 | 3282 | 2916 | 4314 | 1315 | 2999 |
| 2011-03-11 | 10512 | 4597 | 5915 | 4606 | 1611 | 2995 |
| 2011-06-10 | 15118 | 6208 | 8910 | 4976 | 1590 | 3386 |

The first training snapshot on 11 June 2010 contains 5,650 completed purchase gaps. The median is 17 days and the 75th percentile is 42 days. About 93.7% fall within 90 days. This supports a 90-day observation window for repeat purchases. It excludes unfinished gaps and cannot establish a population retention rate. Changes in class mix across dates warrant reporting each validation fold separately.
