# Fact Tables

**Four incremental facts and the marts built on them**

> **Evidence boundary.** Configurations are copied from the dbt models. Row counts and measures come from the **synthetic** fixture built on 25 November 2026. The bad-row behaviour in §6 comes from a probe database built for this documentation.

---

## 1. Summary

| Fact | Type | Grain | Unique key | Rows | Measures |
| --- | --- | --- | --- | ---: | --- |
| `fact_sales_line` | Transaction | Invoice line | `line_hash` | 14 | `quantity`, `unit_price`, `line_revenue`, `is_cancellation` |
| `fact_survey_response` | Transaction | Survey response | `response_id` | 4 | `nps`, `csat`, five ratings, `duration_seconds`, `has_comment` |
| `fact_comment_theme` | Transaction (coding event) | Classified response | `response_id` | 4 | `confidence`, two prompt confidences |
| `fact_churn_score` | Periodic snapshot (per score date) | Customer × score date × model | (`customer_id`, `score_date`, `model_name`) | 6 | `churn_probability` and the eight features |

Every fact uses the same configuration:

```sql
{{ config(
    materialized='incremental',
    unique_key=...,
    incremental_strategy='delete+insert',
    on_schema_change='fail'
) }}
...
{% if is_incremental() %}
where load_id > (select coalesce(max(load_id), 0) from {{ this }})
{% endif %}
```

`delete+insert` deletes target rows whose key appears in the new batch, then inserts the batch. `on_schema_change='fail'` stops a silent column drift. The high-water mark is the loader's `load_id`, so a fact only reads landing rows from files it hasn't processed. See [INCREMENTAL_ETL.md](INCREMENTAL_ETL.md).

## 2. `fact_sales_line`

| Column | Source | Notes |
| --- | --- | --- |
| `line_hash` | Loader | Primary key |
| `load_id` | Loader | Lineage and incremental filter |
| `invoice` | Source | Degenerate dimension. A leading `C` marks a cancellation invoice |
| `invoice_date` | Source | Civil time |
| `customer_key` | `dim_customer` by interval | Null for guest lines |
| `product_key` | `dim_product` | Inner join |
| `date_key` | `dim_date` on `invoice_date::date` | Inner join |
| `customer_id`, `stock_code` | Source | Kept for drill-through and reconciliation |
| `quantity` | Source | Negative for returns and cancellations |
| `unit_price` | Source | `numeric(18,6)` |
| `line_revenue` | Staging | `quantity * price`. Negative for returns |
| `is_cancellation` | Staging | `left(invoice,1) = 'C' or quantity < 0` |

**Additivity.** `quantity` and `line_revenue` are fully additive across all dimensions. `unit_price` is non-additive (average it, weighted by quantity). Net revenue on the fixture is 112.10 across 11 days in `mart_sales_daily`, after the July return of −133.80 and the March cancellation of −40.50.

**Fixture rows worth knowing:**

| Invoice | Lines | Why it matters |
| --- | --- | --- |
| 100001 | 3 (including `ADJ-0`, quantity 0, price 0) | Zero-quantity adjustment line. Not a purchase, not a cancellation |
| 100099 | 2 (−12, −24) | Return without a `C` prefix. Flagged by `quantity < 0`. A WARN in DQ |
| C200050 | 1 (−6) | Cancellation invoice. A WARN in DQ |
| 300001 | 1 | Guest line. Null `customer_key` |
| 200002 | 1 | France line that makes 90002's current country France |

## 3. `fact_survey_response`

| Column group | Columns |
| --- | --- |
| Keys | `response_id`, `survey_key`, `customer_key`, `touchpoint_key`, `date_key` |
| Context | `customer_id`, `invoice` (focal), `order_date`, `start_date`, `end_date`, `recorded_date`, `touchpoint`, `distribution_channel`, `data_class` |
| Scores | `nps` (0–10), `csat` (1–5), `delivery_rating`, `product_quality`, `value_for_money`, `support_quality`, `website_experience` (1–5) |
| Text | `comment_text`, `has_comment` |
| Process | `duration_seconds` |

**Additivity.** Score columns are **non-additive**. Average CSAT and the ratings. NPS isn't an average at all. It's `(promoters − detractors) / responses × 100`, so it must be computed from counts at the query grain. Response count is the additive measure.

| Response | Customer | Start | NPS | CSAT | Touchpoint | Comment |
| --- | --- | --- | ---: | ---: | --- | --- |
| R_siaOclRz3AwzKsb | 90002 | 2010-05-25 19:20 | 6 | 3 | Delivery | "The parcel arrived late and the box was badly crushed." |
| R_OIvGrv5iFlbCBFN | 90001 | 2010-06-13 10:15 | 8 | 4 | Post-purchase email | blank |
| R_GFYGW2WmQzCudiH | 90003 | 2010-10-08 12:15 | 8 | 4 | Post-purchase email | "Nothing stood out, but I would not rule out another order." |
| R_MtECqOxSF2O3GYR | 90004 | 2010-11-09 17:35 | 8 | 4 | Post-purchase email | blank |

Customer 90005 isn't surveyed. Their only invoice is at the generator's clock (1 December 2010 10:00), so no response could finish before it.

## 4. `fact_comment_theme`

| Column | Source |
| --- | --- |
| `response_id`, `load_id` | Classification landing |
| `customer_key`, `date_key` | From `fact_survey_response` (inner join) |
| `theme_key` | `dim_theme` on `theme_code` (left join, null when no theme was published) |
| `seed_theme_code`, `sentiment`, `comment_present` | **Generator manifest** (inner join) |
| `comment_text` | From the response |
| `confidence`, `review_status`, `review_reason` | Classification decision |
| `prompt_a_theme`, `prompt_b_theme`, `prompt_a_confidence`, `prompt_b_confidence`, `model_name` | Classification audit trail |

| Fixture row | Theme | Status | Reason | Model name |
| --- | --- | --- | --- | --- |
| 90002 | delivery (0.95) | accepted | | `manual` |
| 90003 | other (0.70) | accepted | | `manual` |
| 90001 | other (0.00) | pending_review | low_confidence | `blank_comment` |
| 90004 | other (0.00) | pending_review | low_confidence | `blank_comment` |

**Gap F5 (high).** The model inner-joins `stg_survey_manifest`, the generator's own record of the seeded theme and sentiment. A real Qualtrics export has no manifest, so every classification would be dropped, and the reconciliation, which counts manifest rows, would fail. Sentiment also comes only from the manifest. Fix: left-join the manifest, derive sentiment from NPS bands (the same rule the generator uses: 0–6 negative, 7–8 neutral, 9–10 positive), and reconcile against `landing.comment_classification`.

**Gap F12.** Blank comments are stored as theme `other` with confidence 0. The Themes dashboard therefore counts 3 `other` rows, two of which are empty comments. A `no_comment` code, or filtering on `has_comment`, would keep "no topic" and "no text" apart.

## 5. `fact_churn_score`

| Column | Meaning |
| --- | --- |
| `customer_id`, `score_date`, `model_name` | Grain |
| `customer_key` | Version in effect at `score_date` |
| `recency_days`, `frequency`, `monetary_value`, `cancellation_rate` | Purchase features at the score date |
| `latest_nps`, `latest_csat`, `detractor_flag`, `negative_theme_count` | Survey features at the score date. Null when no survey existed yet |
| `churn_probability` | Model output, 0–1 |
| `load_id` | Lineage |

| Customer | Model | Probability | Recency | Frequency | Monetary | Latest NPS |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 90001 | recency_rule | 0.000 | 0 | 1 | 133.80 | null |
| 90001 | logistic_regression | 0.180 | 0 | 1 | 133.80 | null |
| 90001 | gradient_boosting | 0.099 | 0 | 1 | 133.80 | null |
| 90002 | recency_rule | 0.211 | 12 | 2 | 15.00 | 6 |
| 90002 | logistic_regression | 0.137 | 12 | 2 | 15.00 | 6 |
| 90002 | gradient_boosting | 0.296 | 12 | 2 | 15.00 | 6 |

**Additivity.** Probabilities are non-additive. The mean probability is the expected churn rate of the selected customers, which is only meaningful within one model and one score date. Never sum or average across models.

`assert_churn_score_grain` and `assert_churn_score_ranges` (including the detractor-flag consistency rule) cover this fact. It isn't in the `dq` foreign-key or row-count rules (F21).

## 6. What happens to a bad row

A probe inserted a landing response with NPS 11 under a new `load_id`, then ran `dbt build`:

| Observation | Result |
| --- | --- |
| `fact_survey_response` | The bad row was inserted (5 rows) |
| Tests on the fact | Failed. `Completed with 2 errors` |
| Downstream marts and `dq_row_counts` | **Skipped**. `mart_bi_survey` still has the last good 4 rows |
| `dq.dq_run_history` | **No new row** (F4) |
| Next build | Still fails, because the row is in an incremental table |

The good part is that dashboards never see the bad row. The gap is that the fact itself is now dirty (F8), and recovery means deleting the row or running `--full-refresh` after fixing landing. A quarantine pattern routes failing rows to `dq.quarantine_*` before the fact, and keeps facts clean.

## 7. Marts

| Mart | Grain | Built from | Used by |
| --- | --- | --- | --- |
| `mart_bi_survey` | Response | Survey fact, customer version, touchpoint, date, theme | Browser viewer, Tableau "Survey" source |
| `mart_bi_churn` | Customer × score date × model | Churn fact, customer, latest survey at or before the score date | Browser viewer, Tableau "Churn" source |
| `mart_survey_response` | Response | As above, plus customer version number and focal invoice | Analysts |
| `mart_sales_daily` | Day | Sales fact, date | Analysts |
| `theme_summary` | Theme | `dim_theme` left join theme fact | Theme monitoring |
| `theme_review_queue` | Pending classification | Theme fact where `pending_review` | Reviewers |

`mart_bi_survey.customer_segment` is the respondent's NPS band (Promoter 9–10, Passive 7–8, Detractor 0–6). `mart_bi_churn.customer_segment` is the band of the latest NPS at the score date, or `Unscored` when there's none. Customer 90001 is `Unscored` at 1 June because the survey came on 13 June. `assert_churn_dashboard_respects_score_date` enforces that.
