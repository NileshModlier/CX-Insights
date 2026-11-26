# Churn results

These figures are the later-period test at 2010-12-31 23:59:59. The models were fit only on the 2010-06-30 cutoff. Both sets have 640 customers. The training churn rate is 0.308. The test churn rate is 0.430. Full precision is in `ml/churn/metrics.json`.

The label is no purchase in the 90 days after the score date. The primary model is logistic regression, chosen for the highest test PR-AUC.

| Model | ROC-AUC | PR-AUC | Calibration error | Top-decile lift |
| --- | --- | --- | --- | --- |
| Recency rule | 0.811 | 0.833 | 0.162 | 2.327 |
| Logistic regression | 0.810 | 0.834 | 0.067 | 2.327 |
| Gradient boosting | 0.801 | 0.819 | 0.057 | 2.327 |

ROC-AUC is the ranking of churned customers above retained customers. PR-AUC is average precision against the 0.430 base rate. Calibration error is the expected absolute gap between the mean predicted probability and the observed churn rate across ten equal-width bins. Top-decile lift is the churn rate in the 64 highest scores divided by 0.430. That top tenth is entirely churned for every model, so the lift is 2.327 for all three. The probabilities underneath those ranks are not the same: gradient boosting has the smallest calibration error, and the recency rule has the largest.

Logistic regression calibration on the test set:

| Predicted band | Customers | Mean predicted | Observed churn |
| --- | --- | --- | --- |
| 0.0–0.1 | 8 | 0.094 | 0.250 |
| 0.1–0.2 | 161 | 0.162 | 0.193 |
| 0.2–0.3 | 182 | 0.244 | 0.242 |
| 0.3–0.4 | 82 | 0.346 | 0.293 |
| 0.4–0.5 | 53 | 0.447 | 0.585 |
| 0.5–0.6 | 35 | 0.550 | 0.771 |
| 0.6–0.7 | 20 | 0.659 | 0.850 |
| 0.7–0.8 | 25 | 0.748 | 1.000 |
| 0.8–0.9 | 31 | 0.859 | 1.000 |
| 0.9–1.0 | 43 | 0.954 | 1.000 |

The low bands are close to the observed rate. From 0.4 upward the model is too low: customers in those bands churn more often than the probability says. The top bands are still the right place to look. All 64 customers in the top decile churned.

Fixture scores at 2010-06-01 23:59:59, from the same fitted models:

| Customer | Model | Churn probability |
| --- | --- | --- |
| 90001 | Recency rule | 0.000 |
| 90001 | Logistic regression | 0.180 |
| 90001 | Gradient boosting | 0.099 |
| 90002 | Recency rule | 0.211 |
| 90002 | Logistic regression | 0.137 |
| 90002 | Gradient boosting | 0.296 |

Customer 90001 bought on the score date, so the recency rule assigns probability 0. The July return and the June survey are outside the feature cutoff. Customer 90002 is a detractor with a negative theme and a cancellation already on the file. Gradient boosting scores that customer higher. Logistic regression does not. Both numbers are kept on `fact_churn_score`.
