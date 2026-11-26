# Warehouse

CX Insights phase M2 is a PostgreSQL star schema built with dbt Core. A Python loader, using SQLAlchemy, lands source files first. dbt then builds raw, staging, core, and marts.

This warehouse feeds the dashboards in M6. Comment themes are classified in M4 (`ml/themes/eval.md`). Churn scores are in `fact_churn_score`; the model card is `ml/churn/model_card.md`. The Tableau workbook is `tableau/CX Insights.twb`. The same marts open in a browser with `python -m bi`.

## Run

Start PostgreSQL, install the Python packages, then load and build:

```text
docker compose up -d
pip install -r requirements.txt
python -m pipeline run --transactions data/reference/transactions_fixture.csv --survey data/inbox/customer_satisfaction_survey.csv --manifest data/inbox/customer_satisfaction_survey_manifest.csv --classifications data/inbox/comment_classification.csv --churn-scores data/inbox/churn_score.csv
```

`python -m pipeline run` with no paths uses `data/inbox/online_retail_II.xlsx` when that workbook is present, and otherwise the fixture. It also loads the survey export and manifest from `data/inbox` when those files are present.

Connection defaults are the Compose database: host `localhost`, port `5435`, database `cx_insights`, user `cx`, password `cx`. Port 5432 is left free because other local databases already use it. Override them with `CX_DB_HOST`, `CX_DB_PORT`, `CX_DB_NAME`, `CX_DB_USER`, `CX_DB_PASSWORD`, or with `CX_DATABASE_URL` for the Python loader. dbt reads the `CX_DB_*` variables from `dbt/profiles.yml`.

Generate the dbt catalog:

```text
python -m pipeline docs
```

The site files land in `dbt/target`. Serve them with `dbt docs serve --project-dir dbt --profiles-dir dbt`. Model and column descriptions live in the schema YAML under `dbt/`.

Checks:

```text
python -m unittest discover -s tests -v
```

The warehouse tests use a separate database, `cx_insights_test`, and rebuild it.

## Layers

| Layer | Schema | What it holds |
| --- | --- | --- |
| Landing | `landing`, `ops` | Files as loaded. `ops.load_log` is the checksum and watermark log. dbt does not own these tables. |
| Raw | `raw` | Views that cast landing columns. No business rules. |
| Staging | `staging` | Clean lines, responses, the manifest seed, and one current customer row. |
| Core | `core` | Dimensions, facts, and reference seeds. |
| Snapshots | `snapshots` | `customers_snapshot`, the Type 2 history. |
| Marts | `marts` | A conformed survey row and sales by day. |

Facts are incremental. A run picks up landing rows whose `load_id` is greater than the maximum already in the fact. Rebuilding a dimension does not reload old fact rows.

## Star schema

`fact_sales_line` is one accepted invoice line. `fact_survey_response` is one survey response, dated on the survey start. `fact_comment_theme` is one classified theme for that response. The M1 seed is kept beside it as `seed_theme_code`.

`dim_customer` is a versioned customer. `dim_product` is a stock code. `dim_date` is a calendar day, with `date_key` as `YYYYMMDD`. `dim_touchpoint` and `dim_survey` are the survey contract. `dim_theme` is the seven-theme classification list. The label guide and the evaluation are in `ml/themes/eval.md`.

Guest lines have a null `customer_key`. They are not added to `dim_customer`.

```mermaid
erDiagram
    dim_customer ||--o{ fact_sales_line : "version at invoice"
    dim_product ||--o{ fact_sales_line : stock_code
    dim_date ||--o{ fact_sales_line : invoice_date
    dim_customer ||--o{ fact_survey_response : "version at start"
    dim_survey ||--o{ fact_survey_response : instrument
    dim_touchpoint ||--o{ fact_survey_response : touchpoint
    dim_date ||--o{ fact_survey_response : start_date
    fact_survey_response ||--|| fact_comment_theme : response_id
    dim_theme ||--o{ fact_comment_theme : classified_theme
    dim_customer ||--o{ fact_comment_theme : customer_key
    dim_date ||--o{ fact_comment_theme : date_key
```

## Customer Type 2

`stg_customer` keeps one row per customer. Country comes from the latest invoice. `customers_snapshot` uses dbt's check strategy on `country`. A new load that changes the latest country closes the open snapshot row and inserts another.

Snapshot timestamps are the time dbt ran, which is not the invoice clock. `dim_customer` converts them:

- The first version is effective from the customer's first invoice.
- Each later version is effective from `country_observed_at`, the invoice that carried the new country.
- A version ends when the next version starts. The open version ends at `9999-12-31`.

Facts take the version where `effective_from <= event time < effective_to`.

A country change that is already inside a single file does not create two versions, because the snapshot input is one current row. Versions appear when a later load changes that current country. Run `dbt build` after each load. `python -m pipeline run` does that.

## Incremental load

`ops.load_log` records every attempt.

| Control | Rule |
| --- | --- |
| Checksum | SHA-256 of the file bytes. A checksum already stored with status `loaded` is logged as `skipped_duplicate` and is not parsed. |
| Duplicate rows | A new file can still repeat old lines or response ids. Those keys hit the primary key and are counted as `rows_skipped`. |
| Line identity | Hash of invoice, stock code, quantity, price, timestamp, customer, country, and the occurrence of that tuple inside the file. Two identical lines in one invoice both load. The same line in a second file does not. |
| Response identity | `response_id`. |
| Watermark | On a successful load, the latest business timestamp in that file. The source watermark is the maximum among `loaded` rows. A duplicate file does not move it. |

The watermark is an operational high-water mark. It is not the only insert filter. An older line inside a new file is still inserted when its key is new, and dbt then sees it through `load_id`.

## Themes

`fact_comment_theme` carries the classified theme on `theme_key` and the M1 seed on `seed_theme_code`. Sentiment still comes from the manifest. A row with `review_status` of `pending_review` is waiting for a person. Those rows are listed in `theme_review_queue`. `theme_summary` counts accepted and pending rows for each of the seven themes. The classifier, the gold set, and the scores are described in `ml/themes/eval.md`.

## What a build checks

dbt tests, run by `dbt build`, check:

- Sales lines and survey responses in the facts match staging, with no extras and no gaps.
- Line revenue equals quantity times unit price.
- NPS is 0–10 and the five ratings are 1–5.
- The comment-theme fact keeps the manifest seed, sentiment, and comment flag, and an accepted theme has agreeing prompts with confidence of at least 0.6.
- Each customer has one current version, and version intervals do not overlap.
- Fact keys exist on their dimensions.

`tests/test_warehouse.py` loads files twice, loads an overlapping file, and checks the snapshot after a country change.
