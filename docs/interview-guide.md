# Interview guide

Use these as the questions a reviewer can ask, and the answers the project can support. Numbers are the ones in `docs/metrics.md`.

## What did you build?

A warehouse and five dashboards for a synthetic retail survey: NPS, CSAT, the five rating drivers, comment themes, and churn risk. The browser at `python -m bi` and the Tableau workbook read the same two marts.

## What is real, and what is synthetic?

The column layout of the transactions matches UCI Online Retail II. That dataset is not redistributed here. The 14 fixture lines, the 4 survey responses, the 150 gold comments, and the 640-customer churn panel are synthetic. The four fixture theme decisions were written by hand so a build does not call a model.

## How do you stop the survey from seeing the future?

A generated survey starts only after its focal invoice, with a minimum lag. The generator test checks that no response can see a later invoice. On the churn score, features keep invoices and surveys at or before the score timestamp. Customer 90001 is the demonstration: scored 1 June 2010, purchase that morning included, 13 June survey excluded, 15 July return excluded. Monetary value stays 133.80 and latest NPS stays null.

## How is NPS defined on the dashboard?

Promoter is 9–10, Passive is 7–8, Detractor is 0–6. NPS is (promoters − detractors) / responses × 100. Four responses, one detractor, zero promoters: −25. Filtering to Passive removes that detractor and NPS becomes 0. A churn row with no NPS by the score date is Unscored, not a detractor.

## Why are there two theme columns?

`seed_theme_code` is the label the generator stored when it wrote the comment. `theme_key` is the classified theme. The dashboard uses the classified theme. Accepted rows need both prompts to agree and confidence of at least 0.6. Disagreement or invalid JSON publishes no theme. Low confidence publishes the agreed theme and sends the row to review.

## What accuracy can you claim for themes?

The scoring harness, checked by scoring the gold file against itself: macro F1 1, agreement 1, kappa 1. A separate hand example gives macro F1 4/21 and kappa 0.4. There is no stored score from a live model call. Do not quote one.

## Why logistic regression?

On the later test window it has the highest PR-AUC, 0.834, against 0.833 for the recency rule and 0.819 for gradient boosting. ROC-AUC is close: 0.810, 0.811, and 0.801. Gradient boosting is better calibrated (ECE 0.057 against 0.067). The dashboard defaults to logistic regression and still lets you switch models. On the fixture the switch matters: logistic ranks 90001 higher, gradient boosting ranks 90002 higher.

## How is the test honest?

Train as of 30 June 2010, labels through 28 September 2010. Test as of 31 December 2010. The label is "no positive purchase in the next 90 days." A later cancellation is not a retained customer. Medians, the recency scale, and the logistic scaler are fit on the training rows only. The test churn rate is 0.430, so the top-decile lift of 2.33 means every customer in that decile churned.

## What fails data quality, and what warns?

Errors: future dates, duplicate responses, NPS outside 0–10, CSAT outside 1–5, a negative quantity that is not a cancellation, a broken foreign key, and a landing-to-fact row-count mismatch. The current build has zero of those. The one warning is three classified returns. Returns are real retail rows. Treating every negative quantity as an error would fail a clean load.

## What happens if the same file arrives twice?

The loader hashes the raw bytes. A checksum already stored as `loaded` becomes `skipped_duplicate`. The second run of this fixture inserted 0 rows. Facts are also incremental on `load_id`, so a skipped file cannot append again.

## What would you do next?

Run the theme classifier on the 150 gold comments and store that score beside the harness check. Open the workbook in Tableau Desktop and confirm the extracts match the marts. Neither of those has been done in this repository yet.
