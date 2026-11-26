# Resume bullets

- Built a PostgreSQL and dbt warehouse for customer experience, with a slowly changing customer dimension, incremental loads, and checksum duplicate prevention. A second load of the same files inserted 0 rows.
- Generated a Qualtrics-style survey that can only see invoices dated before the response, and published NPS and CSAT on shared filters for country, touchpoint, time, theme, and customer segment. The fixture reads NPS −25 across 4 responses and moves to 0 when detractors are filtered out.
- Classified survey comments into seven themes with a strict JSON schema, temperature 0, two prompts, and a review queue for disagreement, invalid output, or confidence below 0.6. The 150-comment gold set scores at macro F1 1 against itself. A live model score is not claimed.
- Trained a 90-day churn model on a temporal split, 640 customers in each window, using only features known at the score date. Selected logistic regression on test PR-AUC 0.834, with ROC-AUC 0.810, calibration error 0.067, and top-decile lift 2.33, and stored the recency rule and gradient boosting scores beside it.
- Put data-quality rules in the build. The fixture load passes with 279 tests, 0 errors, and 1 warning for three classified return quantities. Broken keys, duplicate responses, invalid NPS or CSAT, future dates, and row-count mismatches fail the build.
