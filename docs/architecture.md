# Architecture

CX Insights is a file-to-dashboard pipeline. Each stage writes a durable output the next stage reads. Nothing in a dashboard is calculated from a file the warehouse has not loaded.

```mermaid
flowchart LR
  files[Inbox files] --> landing[Landing tables]
  landing --> dbt[dbt star schema]
  dbt --> marts[BI marts]
  marts --> viewer[Browser dashboards]
  marts --> tableau[Tableau workbook]
  themes[Theme classifier] --> files
  churn[Churn models] --> files
```

## Sources

| File | Role |
| --- | --- |
| `data/reference/transactions_fixture.csv` | 14 synthetic invoice lines in the Online Retail II column layout |
| `data/inbox/customer_satisfaction_survey.csv` | 4 synthetic Qualtrics responses |
| `data/inbox/customer_satisfaction_survey_manifest.csv` | Seed theme and sentiment written with the survey |
| `data/inbox/comment_classification.csv` | Hand-adjudicated theme decisions for those 4 comments |
| `data/inbox/churn_score.csv` | 6 scores: 2 fixture customers times 3 models |

`python -m generator` builds the survey from the transactions. A survey can only see invoices dated before it starts. `python -m ml.themes` classifies comments. `python -m ml.churn` fits the panel and writes fixture scores. The fixture classification file is hand-written so a warehouse build does not call a language model.

## Warehouse

`python -m pipeline run` loads files into PostgreSQL, then runs `dbt build`.

| Schema | What it holds |
| --- | --- |
| `landing` | One row per source record, plus the file it came from |
| `ops` | `load_log`: checksum, status, rows read, rows inserted, watermark |
| `raw` | Typed views over landing |
| `staging` | Cleaned entities, including the cancellation flag |
| `snapshots` | `customers_snapshot`, check strategy on country |
| `core` | Dimensions and facts |
| `marts` | Survey, theme, churn, and the two dashboard marts |
| `dq` | Rule results, exceptions, row counts, and run history |

Dimensions: customer, product, touchpoint, survey, theme, date. Facts: survey response, sales line, comment theme, churn score. `dim_customer` is slowly changing on country. A fact stores the customer version that was current at the event time.

A second load of the same file bytes is `skipped_duplicate`. Facts are incremental on `load_id` and do not insert that file again.

## Dashboard marts

`marts.mart_bi_survey` is one row per response. Country comes from the customer version on the response. Customer segment is Promoter for NPS 9–10, Passive for 7–8, and Detractor for 0–6. Theme is the classified theme, or `unknown` when the classification published none.

`marts.mart_bi_churn` is one row per customer, score date, and model. Touchpoint and theme come from the latest survey with `start_date` at or before the score date. Customer 90001 is scored on 1 June 2010 and surveyed on 13 June 2010, so that later survey stays off the score: segment `Unscored`, touchpoint `Unknown`, theme `unknown`.

## Experience

`python -m bi` serves `http://127.0.0.1:8765`. The page requests `/api/survey` and `/api/churn`. Filter values are bound SQL parameters. NPS and means are computed in `bi/metrics.py` from the returned rows.

`tableau/CX Insights.twb` points at the same two marts. Tableau Desktop was not available when the workbook was written, so the verified walkthrough is the browser.
