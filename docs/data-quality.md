# Data quality

CX Insights phase M3 checks the warehouse after each dbt build. The rules live in dbt. Their current status, the rows that failed, the landing-to-fact counts, and one summary row per run are stored in the `dq` schema.

M3 adds this quality layer only. There is no machine-learning model and no Tableau workbook.

## Run

Load and build as usual. `python -m pipeline run` calls `dbt build`, which refreshes the quality views and appends a run-history row.

```text
python -m pipeline run --transactions data/reference/transactions_fixture.csv --survey data/inbox/customer_satisfaction_survey.csv --manifest data/inbox/customer_satisfaction_survey_manifest.csv
```

Read the latest result:

```text
select rule_id, severity, status, exception_count
from dq.dq_results
order by severity, rule_id;

select source_relation, entity_key, detail
from dq.dq_exceptions
order by severity, rule_id, entity_key;

select entity_name, source_count, target_count, difference, status
from dq.dq_row_counts
order by entity_name;

select dq_run_id, recorded_at, error_count, warn_count, alert_level
from dq.dq_run_history
order by recorded_at desc;
```

The connection is the warehouse connection: host `localhost`, port `5435`, database `cx_insights`.

## Alert levels

| Level | Meaning | dbt result |
| --- | --- | --- |
| ERROR | The row breaks a rule the warehouse must satisfy. | `dbt build` fails. |
| WARN | The row is allowed and should be reviewed. | `dbt build` completes and reports a warning. |

`dq.dq_run_history.alert_level` is `ERROR` when any error rule failed on that run, `WARN` when the only failures are warnings, and `PASS` when every rule is clean.

## Generic dbt tests

Unique, not null, relationship, and accepted-value tests are declared on the model and seed columns.

| Test | What it covers |
| --- | --- |
| Unique | Dimension keys, fact grain (`line_hash`, `response_id`), and load identity. |
| Not null | Keys, scores, quantity, the cancellation flag, and revenue. |
| Relationships | Fact keys to `dim_product`, `dim_date`, `dim_customer`, `dim_survey`, `dim_touchpoint`, and `dim_theme`. A null `customer_key` is allowed on a guest line. |
| Accepted values | NPS 0–10, CSAT 1–5, touchpoint, distribution channel `email`, data class `synthetic`, sentiment, load status, and rule severity. |

Column tests live in `dbt/models/raw/schema.yml`, `dbt/models/staging/schema.yml`, `dbt/models/core/schema.yml`, and `dbt/seeds/schema.yml`. `dbt/tests/assert_score_ranges.sql` still rejects a response whose NPS or 1–5 ratings fall outside those ranges.

## Custom rules

The catalog is the seed `dq.dq_rule`. Each failing row is one row in `dq.dq_exceptions`. `dq.dq_results` lists every rule, including rules with zero exceptions.

| Rule | Severity | Fails when |
| --- | --- | --- |
| Future dates | ERROR | An invoice timestamp or a survey start, end, recorded, or order timestamp is after the database clock. |
| Duplicate responses | ERROR | The same `response_id` appears on more than one `fact_survey_response` row. |
| Invalid NPS | ERROR | NPS is null, outside 0–10, or not a whole number. |
| Invalid CSAT | ERROR | CSAT is null, outside 1–5, or not a whole number. |
| Negative quantities | ERROR | Quantity is negative and the line is not a cancellation. |
| Classified return quantities | WARN | Quantity is negative and `is_cancellation` is true. |
| Broken foreign keys | ERROR | A fact key is missing from its dimension. A null customer key is not a failure. |
| Row count reconciliation | ERROR | A landing count differs from the fact count. |

The singular tests in `dbt/tests/` read `dq_exceptions` for one rule each. Error rules are tagged `dq_error`. The return rule is tagged `dq_warn` and uses dbt severity `warn`.

Online Retail II records returns as negative quantities. The loader marks those lines `is_cancellation` when the invoice starts with `C` or the quantity is already negative. The fixture therefore has three classified returns: invoice `100099` (quantities -12 and -24) and invoice `C200050` (quantity -6). A clean build keeps those three rows as warnings and does not fail. A negative quantity written onto a line that is not a cancellation is an error.

## Reconciliation

| Object | Grain | What it stores |
| --- | --- | --- |
| `dq.dq_results` | One row per rule | Severity, status (`pass` or `fail`), and exception count for the current warehouse. |
| `dq.dq_run_history` | One row per dbt run | Run id, timestamp, error count, warning count, and alert level. Each build appends a row. |
| `dq.dq_row_counts` | One row per entity | Landing count, fact count, difference, and status for sales lines, survey responses, and comment themes. |
| `dq.dq_exceptions` | One row per failing check | Rule, severity, relation, entity key, and a short detail string. |

`dq_results`, `dq_row_counts`, and `dq_exceptions` are views, so they follow the tables immediately. `dq_run_history` is an incremental table. A new row is written when that model runs, which `dbt build` does on every pipeline run.

## Injected failures

`tests/test_data_quality.py` loads the fixture into `cx_insights_test`, builds, and checks that every error rule passes. It then inserts rows straight into the facts:

| Row | What is wrong |
| --- | --- |
| Two `fact_survey_response` rows with `response_id` `DQ-DUP` | Duplicate response. |
| `DQ-BAD` | NPS 11, CSAT 0, start date in 2099, customer key `dq-missing-customer`. |
| Sales line `dq-negative` | Quantity -5 with `is_cancellation` false. |
| Sales line `dq-future-sale` | Invoice date in 2099, product key `dq-missing-product`, date key `20990601`. |

The extra fact rows also make the sales and survey counts disagree with landing. The test asserts each of those rules returns the injected keys, asserts `dbt test --select tag:dq_error` exits non-zero, and asserts the new run-history row has alert level `ERROR`. The three classified returns remain warnings.

```text
python -m unittest tests.test_data_quality -v
```
