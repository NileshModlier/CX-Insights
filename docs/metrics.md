# Metrics

Figures below are from the fixture loaded into `cx_insights` on 25 November 2026, from `ml/churn/metrics.json`, and from the theme scoring harness. Full model precision is in the JSON file. Tables here use three decimal places.

## Response counts

`marts.mart_bi_survey` has 4 responses.

| Customer | Country | Touchpoint | Month | Theme | Segment | NPS | CSAT | Review |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 90001 | United Kingdom | Post-purchase email | 2010-06 | other | Passive | 8 | 4 | pending_review |
| 90002 | France | Delivery | 2010-05 | delivery | Detractor | 6 | 3 | accepted |
| 90003 | United Kingdom | Post-purchase email | 2010-10 | other | Passive | 8 | 4 | accepted |
| 90004 | Germany | Post-purchase email | 2010-11 | other | Passive | 8 | 4 | pending_review |

NPS is (promoters − detractors) / responses × 100. Promoters are NPS 9–10. There are 0 promoters and 1 detractor, so NPS is −25. Mean CSAT is (4 + 3 + 4 + 4) / 4 = 3.75.

Mean driver ratings on all 4 responses: delivery 3.75, quality 3.75, value 4.00, support 3.75, website 4.00.

Filtered slices used in the demo:

| Filter | Responses | NPS | Mean CSAT |
| --- | --- | --- | --- |
| None | 4 | −25 | 3.75 |
| Segment = Passive | 3 | 0 | 4.00 |
| Country = Germany | 1 | 0 | 4.00 |
| Theme = delivery | 1 | −100 | 3.00 |
| Country = Germany and theme = delivery | 0 | — | — |

`marts.mart_bi_churn` has 6 rows. Logistic regression, the default model:

| Customer | Probability | Segment | Theme | Recency (days) |
| --- | --- | --- | --- | --- |
| 90001 | 0.180 | Unscored | unknown | 0 |
| 90002 | 0.137 | Detractor | delivery | 12 |

Gradient boosting scores the same customers at 0.099 and 0.296. The two models disagree on who is riskier. Both scores are stored.

## Theme accuracy

The gold set has 150 hand-labelled comments: delivery 22, quality 22, value 22, support 21, website 21, returns 21, other 21.

Scoring that file against itself is the harness check. Macro F1, percent agreement, and Cohen's kappa are all 1.

A worked example in `tests/test_themes.py` is gold `delivery, delivery, quality` against predictions `delivery, quality, quality`. Delivery F1 is 2/3, quality F1 is 2/3, macro F1 is 4/21, agreement is 2/3, and kappa is 0.4.

A live language-model score is not stored. `ml/themes/eval.md` says that number is produced only after `python -m ml.themes classify` and `python -m ml.themes evaluate`, and it changes when the model changes. The four fixture comments were labelled by hand: one accepted `delivery`, one accepted `other`, and two blank comments left on the review queue as `other` with confidence 0.

## Model metrics

Training population: 640 customers as of 30 June 2010. Test population: 640 customers as of 31 December 2010. The train label window ends 28 September 2010, before the test score date. Label horizon is 90 days. Train churn rate is 0.308. Test churn rate is 0.430. The panel is synthetic. It is not the UCI extract and it is not the five-customer fixture.

Primary model is logistic regression, chosen by test PR-AUC.

| Model | ROC-AUC | PR-AUC | ECE | Top-decile lift |
| --- | --- | --- | --- | --- |
| Recency rule | 0.811 | 0.833 | 0.162 | 2.327 |
| Logistic regression | 0.810 | 0.834 | 0.067 | 2.327 |
| Gradient boosting | 0.801 | 0.819 | 0.057 | 2.327 |

Top-decile lift is the same for all three because the highest 64 test scores in each model are all churned. Gradient boosting has the lowest calibration error. Logistic regression has the highest PR-AUC, so it is the default on the dashboard.

Missing NPS is filled with 8 and missing CSAT with 4 inside the trained models only. Those fills are the training medians. The warehouse stores null when the customer had no survey by the score date. Customer 90001 shows that: monetary value 133.80 excludes the 15 July return, and latest NPS is null because the 13 June survey is after the score date.

## Data-quality metrics

The M6 `dbt build` finished `PASS=279 WARN=1 ERROR=0`.

| Rule | Severity | Status | Exceptions |
| --- | --- | --- | --- |
| future_date | ERROR | pass | 0 |
| duplicate_response | ERROR | pass | 0 |
| invalid_nps | ERROR | pass | 0 |
| invalid_csat | ERROR | pass | 0 |
| negative_quantity | ERROR | pass | 0 |
| broken_foreign_key | ERROR | pass | 0 |
| row_count_mismatch | ERROR | pass | 0 |
| classified_return | WARN | fail | 3 |

The warning is the three legitimate return lines: invoice 100099 quantities −12 and −24, and cancellation C200050 quantity −6. The latest `dq.dq_run_history` row is alert `WARN`, error count 0, warn count 1.

Row counts reconcile: 14 sales lines, 4 survey responses, 4 comment-theme rows.

## Load metrics

First load of the fixture files:

| Source | Status | Read | Inserted |
| --- | --- | --- | --- |
| transactions | loaded | 14 | 14 |
| survey | loaded | 4 | 4 |
| manifest | loaded | 4 | 4 |
| classifications | loaded | 4 | 4 |
| churn_scores | loaded | 6 | 6 |

A second load of the same bytes recorded `skipped_duplicate` for all five sources, with 0 rows read and 0 rows inserted. Fact counts stayed at 14 sales lines, 4 responses, 4 themes, and 6 churn scores.
