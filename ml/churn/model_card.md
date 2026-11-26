# Churn model card

CX Insights scores the chance that a customer makes no purchase in the 90 days after a score date. The warehouse table is `fact_churn_score`. There is no Tableau workbook.

## Intended use

The score is a ranking aid for customers who already have at least one purchase on or before the score date. It is not a decision to refuse service, and it is not a forecast of why a customer would leave. Three scores are stored for every customer so the recency rule, the logistic regression, and the gradient boosting model can be compared.

The primary model is logistic regression. On the later-period test it has the highest PR-AUC. The published numbers are in `ml/churn/results.md` and `ml/churn/metrics.json`.

## Label

A customer is retained when a purchase invoice falls in the window after the score date and up to 90 days later, inclusive of the end. A purchase is a line with positive quantity that is not a cancellation. A cancellation is an invoice that starts with `C` or a line with negative quantity. A later cancellation does not count as a purchase, so it does not clear the churn label.

The label is not one of the model inputs.

## Features

Every feature uses only lines and surveys with a timestamp at or before the score date.

| Feature | Definition |
| --- | --- |
| Recency | Days from the latest purchase date to the score date. A purchase on the score date has recency 0. |
| Frequency | Count of distinct purchase invoices in that history. |
| Monetary value | Net line revenue, quantity times price, including cancellation lines. |
| Cancellation rate | Share of history lines that are cancellations. |
| Latest NPS | NPS on the latest survey at or before the score date. Empty when the customer has none. |
| Latest CSAT | CSAT on that same survey. |
| Detractor flag | 1 when that NPS is 0 through 6. 0 when NPS is 7 through 10 or missing. |
| Negative themes | Count of surveys in that history whose sentiment is negative. |

Missing NPS and CSAT are filled with the training-set median only inside the logistic and boosting models. The fact keeps the empty value. The medians on this run are NPS 8 and CSAT 4. The detractor flag is set before that fill, so a missing survey stays a non-detractor.

## Temporal split

| Role | Score date | What it is for |
| --- | --- | --- |
| Train | 2010-06-30 23:59:59 | Fit the scaler, the logistic regression, the gradient boosting model, the NPS and CSAT medians, and the recency scale. |
| Train labels | through 2010-09-28 23:59:59 | The 90 days after the training score date. |
| Test | 2010-12-31 23:59:59 | Scores and metrics. This cutoff is after the training label window. |

The same customer may appear in both sets. The test row does not use the test label as a feature, and the training fit does not see the test rows. Purchases after a row's own score date are invisible to that row's features.

## Models

The recency rule is `recency / (recency + 45)`. The scale 45 is the median training recency. It is not fit to the label.

Logistic regression uses scikit-learn `LogisticRegression` (`max_iter=1000`, `random_state=42`) on features standardised with a `StandardScaler` fit on the training rows only.

Gradient boosting uses `GradientBoostingClassifier` with 80 trees, depth 2, learning rate 0.08, and `random_state=42`, on the unscaled imputed features.

The training population is a seeded synthetic panel of 640 customers (`seed=42`) in `ml/churn/panel.py`. It uses the same line and survey fields as the warehouse. The checked-in retail fixture has five customers, which is too small for a later-period test, and the UCI extract is not stored in this project. The panel's label is the presence or absence of a later purchase. It is not copied from the features.

## Warehouse output

`data/inbox/churn_score.csv` applies the trained models to the fixture at 2010-06-01 23:59:59. Only customers 90001 and 90002 have a purchase by that evening. The loader writes `landing.churn_score`, and dbt builds `fact_churn_score` with the customer version in effect at the score timestamp.

At that cutoff, customer 90001 has recency 0, one purchase invoice, monetary value 133.80, and no survey. The 15 July return and the 13 June survey are both after the cutoff, so they are not in the features. Customer 90002 has recency 12, monetary value 15.00, cancellation rate 0.333333, NPS 6, CSAT 3, a detractor flag, and one negative theme.

Rebuild the file with:

```text
python -m ml.churn
```

Load it with:

```text
python -m pipeline run --transactions data/reference/transactions_fixture.csv --survey data/inbox/customer_satisfaction_survey.csv --manifest data/inbox/customer_satisfaction_survey_manifest.csv --classifications data/inbox/comment_classification.csv --churn-scores data/inbox/churn_score.csv
```

The published metrics were computed with numpy 2.4.6 and scikit-learn 1.7.2.

## Limitations

The panel is synthetic. A score on the real Online Retail II extract would need that file to be loaded and the model refit; the metrics in `results.md` would change. The top tenth of the test scores are all churned, so the three models share the same top-decile lift even though their probabilities differ. Logistic regression and gradient boosting are better calibrated than the recency rule. On the two fixture customers they do not rank the same person first.
