# Data Quality

**Checks from the generator to the dashboard, and what they miss**

> **Evidence boundary.** Test counts come from the dbt manifest. Results are from `dbt build` **runs** on 25 November 2026 against the **synthetic** fixture: `PASS=279 WARN=1 ERROR=0`, matching the repository's recorded run. Findings F4, F6, F7, and F8 come from probes run for this documentation.

---

## 1. Defence in depth

```mermaid
flowchart TD
  G[Generator checks<br/>headers · ranges · dates · no-future replay] --> L[Loader checks<br/>Online Retail II columns · Qualtrics header contract<br/>enums · churn probability 0–1]
  L --> T1[dbt generic tests · 224<br/>not_null 143 · unique 39 · accepted_values 30 · relationships 12]
  T1 --> T2[dbt singular tests · 19<br/>grain · reconciliation · SCD integrity · business rules]
  T2 --> R[dq rule catalogue · 8 rules<br/>dq_exceptions → dq_results]
  R --> C[dq_row_counts<br/>landing vs fact]
  C --> H[dq_run_history<br/>PASS · WARN · ERROR per run]
```

| Layer | Where | Fails how |
| --- | --- | --- |
| Generator | `generator/validate.py`, `python -m generator --validate` | Refuses to write the file |
| Loader | `pipeline/load.py`, `generator/transactions.py`, `generator/validate.read_survey` | Exception. The transaction rolls back |
| dbt tests | `dbt/models/**/schema.yml`, `dbt/tests/*.sql` | `dbt build` exits non-zero on ERROR. Downstream nodes are skipped |
| DQ catalogue | `dq` schema | Exceptions are rows. Seven ERROR rules are wired to `dq_error`-tagged tests |

## 2. Test inventory

| Kind | Count | Severity |
| --- | ---: | --- |
| `not_null` | 143 | error |
| `unique` | 39 | error |
| `accepted_values` | 30 | error |
| `relationships` | 12 | error |
| Singular | 19 | 18 error (7 tagged `dq_error`), 1 warn (`dq_warn`) |
| **Total** | **243** | 242 error, 1 warn |

With 32 models, 4 seeds, and 1 snapshot, `dbt build` runs 280 nodes.

### Singular tests

| Test | Guards |
| --- | --- |
| `assert_sales_lines_match_landing`, `assert_survey_responses_match_landing` | Fact keys equal staging keys (see F6) |
| `assert_line_revenue` | `line_revenue = quantity × unit_price` |
| `assert_score_ranges` | NPS 0–10, CSAT and ratings 1–5 |
| `assert_customer_segment` | Segment bands match NPS |
| `assert_one_current_customer_version`, `assert_customer_versions_do_not_overlap` | Type 2 integrity |
| `assert_comment_theme_matches_seed` | Seed, sentiment, and comment flag match the manifest. Accepted rows have agreeing prompts and confidence ≥ 0.6. Review reasons are consistent |
| `assert_churn_score_grain`, `assert_churn_score_ranges` | One score per grain. Ranges. Detractor flag agrees with NPS |
| `assert_churn_dashboard_respects_score_date` | No survey context leaks into a score that predates it |
| `assert_no_future_dates`, `assert_no_duplicate_responses`, `assert_no_invalid_nps`, `assert_no_invalid_csat`, `assert_no_negative_quantities`, `assert_no_broken_foreign_keys`, `assert_row_counts_reconcile` | Read `dq_exceptions` for one ERROR rule each. Tagged `dq_error` |
| `warn_classified_return_quantities` | Reads the WARN rule. Severity `warn` |

## 3. Rule catalogue (`dq.dq_rule`)

| rule_id | Severity | Fails when | Latest status |
| --- | --- | --- | --- |
| `future_date` | ERROR | Any invoice or survey timestamp is after `current_timestamp` | pass, 0 |
| `duplicate_response` | ERROR | A `response_id` appears twice in the fact | pass, 0 |
| `invalid_nps` | ERROR | NPS null, outside 0–10, or fractional | pass, 0 |
| `invalid_csat` | ERROR | CSAT null, outside 1–5, or fractional | pass, 0 |
| `negative_quantity` | ERROR | Quantity < 0 and not a cancellation | pass, 0 |
| `classified_return` | WARN | Quantity < 0 and a cancellation | **fail, 3** |
| `broken_foreign_key` | ERROR | A non-null fact key is missing from its dimension (11 checks over three facts) | pass, 0 |
| `row_count_mismatch` | ERROR | Landing count ≠ fact count for sales, responses, or comment themes | pass, 0 |

The three warnings are legitimate returns: invoice 100099 (−12 and −24, no `C` prefix) and cancellation C200050 (−6).

| Output | Grain | Materialisation |
| --- | --- | --- |
| `dq.dq_exceptions` | One failing entity per rule, with a readable `detail` | View |
| `dq.dq_results` | One row per rule, including rules with zero exceptions | View |
| `dq.dq_row_counts` | One row per reconciled entity: sales 14/14, responses 4/4, comment themes 4/4 | View |
| `dq.dq_run_history` | One row per dbt invocation (`invocation_id`), with error count, warning count, and alert level | Incremental append |

## 4. Injected-failure test (Tested)

`tests/test_data_quality.py` builds the fixture, asserts every ERROR rule passes and the WARN rule shows 3, then writes bad rows directly into the facts:

| Injected | Expected rule |
| --- | --- |
| Two rows with `response_id` `DQ-DUP` | `duplicate_response` |
| `DQ-BAD`: NPS 11, CSAT 0, start in 2099, unknown customer key | `invalid_nps`, `invalid_csat`, `future_date`, `broken_foreign_key` |
| `dq-negative`: quantity −5, not a cancellation | `negative_quantity` |
| `dq-future-sale`: 2099 date, unknown product and date keys | `future_date`, `broken_foreign_key` |
| Extra fact rows | `row_count_mismatch` on sales and responses |

It then asserts `dbt test --select tag:dq_error` exits non-zero, runs `dbt run --select dq_run_history`, and checks that the new history row is `ERROR`.

## 5. What the checks miss

### F4 (high): a failing build doesn't record itself

`dq_run_history` sits downstream of `dq_exceptions`. When an ERROR test fails inside `dbt build`, dbt skips the downstream nodes, including the history model. A probe that loaded an NPS 11 response confirmed it: the build reported 2 errors, the marts were skipped, and `dq_run_history` gained **no row**. The repository's test gets its `ERROR` row only because it runs `dbt run --select dq_run_history` separately.

Fix: in `pipeline.dbt_runner.build()`, always run `dbt run --select dq_results dq_run_history` after `dbt build`, even when the build failed, before raising. Or write run results from an `on-run-end` hook using the `results` context.

### F6 (medium): two landing-match tests only detect gaps

```sql
select line_hash from fact except select line_hash from stg
union all
select line_hash from stg except select line_hash from fact
```

PostgreSQL gives `UNION` and `EXCEPT` equal precedence and evaluates them left to right, so this is `((fact − stg) ∪ stg) − fact`. An **extra** fact row is added by the first branch and removed again by the last `EXCEPT`. A probe inserted one extra sales line: the test as written returned **0** rows, and the parenthesised version returned **1**. The row-count rule caught the extra row, so the build still failed. The test's stated purpose ("no extras and no gaps") isn't met by the test itself. Fix: wrap each `EXCEPT` in parentheses.

### F7 (medium): `negative_quantity` can't fire on pipeline data

Staging defines `is_cancellation = left(invoice,1) = 'C' or quantity < 0`. Every negative quantity is therefore a cancellation by construction. A probe confirmed `0` rows where `quantity < 0 and not is_cancellation`. The ERROR rule fires only on rows written straight into the fact, as the test does. Either narrow `is_cancellation` to the `C` prefix and classify other negatives explicitly as returns, or retire the rule and say so.

### F8 (medium): bad rows stay in incremental facts

The NPS 11 probe left the bad row in `fact_survey_response` (5 rows). The marts were protected (still 4), but every later build fails until someone deletes the row or runs a full refresh. A quarantine step would keep facts clean, for example a `stg_survey_response_valid` / `stg_survey_response_rejected` split with a WARN rule on the rejected count.

### Other gaps

| ID | Gap | Fix |
| --- | --- | --- |
| F21 | `fact_churn_score` isn't in the FK or row-count rules | Add `customer_key` FK and landing-vs-fact count |
| — | No `freshness` on sources | `loaded_at_field: started_at` on `ops.load_log`, warn after 1 day |
| — | Survey score ranges aren't checked at load | They're caught in dbt, after landing. Checking at load keeps landing clean |
| — | `data_class` accepted values is only `synthetic` | Intentional guard. Change it deliberately when real data arrives |
| — | `future_date` compares naive timestamps to the server clock | Fine for 2010 data. Normalise time zones for live data |
| F1 | No test that a fact's event time lies inside its customer version | Add an interval test ([DIMENSIONS.md](DIMENSIONS.md) §2.4) |

## 6. Operating the checks

```sql
-- Latest rule status
select rule_id, severity, status, exception_count from dq.dq_results order by severity, rule_id;

-- What failed
select rule_id, source_relation, entity_key, detail from dq.dq_exceptions order by severity, rule_id;

-- Reconciliation
select entity_name, source_count, target_count, difference, status from dq.dq_row_counts;

-- Trend
select recorded_at, alert_level, error_count, warn_count from dq.dq_run_history order by recorded_at desc;

-- Load audit
select load_id, source_name, status, rows_read, rows_inserted, rows_skipped, watermark_value
from ops.load_log order by load_id desc;
```

| Alert level | Action |
| --- | --- |
| PASS | None |
| WARN | Review `dq_exceptions` for WARN rules. On the fixture the 3 returns are expected |
| ERROR | The build failed and marts weren't refreshed. Fix landing, delete or quarantine the bad rows, rebuild. With F4 unfixed, check the dbt exit code, not only `dq_run_history` |

## 7. Recommended next steps

1. Record failed runs (F4).
2. Parenthesise the two landing-match tests (F6).
3. Decide the cancellation definition, and make `negative_quantity` reachable or retire it (F7).
4. Add a quarantine path (F8).
5. Add source freshness, a churn-fact reconciliation, and the Type 2 interval test.
6. Send `dq_run_history` WARN and ERROR rows to a channel the team reads.
