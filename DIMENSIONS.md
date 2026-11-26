# Dimensions

**Six dimensions: one Type 2, one Type 1, one generated, three seeded**

> **Evidence boundary.** Definitions are taken from the dbt models. Row counts and examples are from the **synthetic** fixture, built on 25 November 2026. The late-arriving behaviour in §2.4 comes from a **probe database** built for this documentation. It isn't part of the repository's tests.

---

## 1. Summary

| Dimension | Grain | Key | Source | Change handling | Rows |
| --- | --- | --- | --- | --- | ---: |
| `dim_customer` | Customer version | `customer_key` (snapshot hash) | `customers_snapshot` ← `stg_customer` | **Type 2** on `country` | 5 |
| `dim_product` | Stock code | `product_key = md5(stock_code)` | `stg_transaction_line` | **Type 1**: latest description wins | 6 |
| `dim_date` | Calendar day | `date_key` (`YYYYMMDD`) | `generate_series` spine | Static, widened by data | 1,461 |
| `dim_touchpoint` | Touchpoint | `touchpoint_key` | Seed `touchpoint.csv` | Version-controlled | 6 |
| `dim_survey` | Survey instrument | `survey_key` | Seed `survey.csv` | Version-controlled | 1 |
| `dim_theme` | Classification theme | `theme_key` | Seed `theme.csv` | Version-controlled | 7 |

All six are materialised as tables in `core` and rebuilt in full on every `dbt build`.

## 2. `dim_customer` (Type 2)

### 2.1 How a version is made

```mermaid
flowchart LR
  L[stg_transaction_line<br/>all lines with a customer id] --> C[stg_customer<br/>one row per customer:<br/>country of the latest invoice,<br/>country_observed_at, first_invoice_at]
  C --> S[(customers_snapshot<br/>strategy: check<br/>check_cols: country)]
  S --> D[dim_customer<br/>effective_from / effective_to<br/>in invoice time]
```

| Step | Rule |
| --- | --- |
| Current row | `stg_customer` ranks a customer's lines by `invoice_date desc, invoice desc` and keeps the first. Its country is the current country |
| Change detection | The dbt snapshot (`strategy='check'`, `check_cols=['country']`, `unique_key='customer_id'`) closes the open row and inserts a new one when the country differs |
| Snapshot time vs business time | `dbt_valid_from` and `dbt_valid_to` are the time dbt ran, not the invoice clock. `dim_customer` converts them |
| `effective_from` | Version 1 starts at `first_invoice_at`. Later versions start at `country_observed_at`, the invoice that carried the new country |
| `effective_to` | The next version's `country_observed_at`, or `9999-12-31` for the open version |
| `is_current` | `dbt_valid_to is null` |
| `customer_key` | `dbt_scd_id`, stable for a version as long as the snapshot table is kept |

### 2.2 Columns

| Column | Type | Meaning |
| --- | --- | --- |
| `customer_key` | text | Surrogate key of the version |
| `customer_id` | text | Natural key. `12346.0` from Excel is stored as `12346` |
| `country` | text | Country for this version |
| `version_number` | bigint | 1, 2, … per customer in snapshot order |
| `effective_from`, `effective_to` | timestamp | Half-open validity interval in invoice time |
| `is_current` | boolean | Open snapshot row |
| `snapshot_valid_from`, `snapshot_valid_to` | timestamp | Raw dbt snapshot interval, kept for audit |

Guest checkout lines (no customer id) aren't customers. They carry a null `customer_key` on the sales fact, and the relationship test allows that.

### 2.3 Worked example: a change inside one file (F14)

Customer 90002 bought in the United Kingdom on 1 March 2010 and in France on 20 May 2010. Both lines are in the same fixture file, so the snapshot only ever sees the current row (France), and there's one version:

| customer_id | country | version | effective_from | effective_to |
| --- | --- | ---: | --- | --- |
| 90002 | France | 1 | 2010-03-01 11:00 | 9999-12-31 |

The March United Kingdom invoices therefore report France. The repository documents this ("a country change that is already inside a single file does not create two versions"). The fix is to build versions from the ordered invoice history, using `lag(country)` over invoice time, and keep the snapshot only as an audit trail.

### 2.4 Worked example: a late-arriving change (F1)

The repository's own test adds a December 2010 France line for customer 90001, which correctly creates version 2. The probe below adds a line **between** existing events:

| Step | Action |
| --- | --- |
| 1 | Fixture loaded and built. Customer 90003 has invoices on 1 August, 1 September, and 1 October 2010 (UK) and a survey on 8 October |
| 2 | A new file adds invoice 400004 on 5 October 2010 for 90003 in France. `python -m pipeline run --transactions late_line.csv` |
| 3 | Build passes: `PASS=279 WARN=1 ERROR=0` |

| Result | Value |
| --- | --- |
| `dim_customer` | Version 1 UK, 1 Aug to **5 Oct**. Version 2 France, 5 Oct onward |
| New sales line 400004 | Version 2 (France). Correct |
| Survey on 8 October | Still **version 1 (UK)**. By the interval rule it should be version 2 |

The cause is that `fact_survey_response` is incremental on `load_id`. Only new landing rows are joined to the dimension, so existing facts keep the key chosen when they were inserted. No test checks that a fact's event time lies inside its version's interval.

**Fix options:**

| Option | How | Trade-off |
| --- | --- | --- |
| Re-key in a post-hook | After `dim_customer`, update facts for customers whose versions changed in this run | Targeted. Needs a "changed customers" set |
| Resolve in marts | Keep `customer_id` and event time on facts. Join the dimension by interval in the marts | Always correct. Marts do the interval join on every build |
| Full refresh on dimension change | `dbt build --full-refresh -s fact_*` when versions change | Simple. Expensive at Online Retail II scale |
| Test | `select … from fact f join dim_customer d using (customer_key) where f.event_time < d.effective_from or f.event_time >= d.effective_to` | Detects the drift. Doesn't fix it |

### 2.5 Tests

| Test | Checks |
| --- | --- |
| `unique` and `not_null` on `customer_key` | Surrogate key integrity |
| `not_null` on `customer_id`, `country`, `version_number`, `effective_from`, `effective_to`, `is_current` | Completeness |
| `assert_one_current_customer_version` | At most one open version per customer |
| `assert_customer_versions_do_not_overlap` | No two versions of a customer overlap in time |
| `tests/test_warehouse.py` | A later France line for 90001 produces a second version, and facts stay consistent |

## 3. `dim_product` (Type 1)

| Column | Rule |
| --- | --- |
| `product_key` | `md5(stock_code)` |
| `stock_code` | Text. Blank codes become `UNKNOWN` in staging |
| `product_name` | Description from the latest line by `invoice_date desc, line_hash desc`. Blank descriptions become `Unknown` |

Fixture members: `ADJ-0`, `BOX-1`, `FRM-1`, `LAN-1`, `MUG-1`, `TOTE-1`. Online Retail II has stock codes that aren't products (postage, manual adjustments, bank charges). `ADJ-0` in the fixture stands in for those. A production model would add a `product_type` attribute so revenue can exclude them.

Because the description is Type 1, a renamed product rewrites history on every report. That's the usual choice for descriptions, but it should be a stated decision.

## 4. Seeded dimensions

### `dim_touchpoint`

| touchpoint_key | touchpoint_name |
| ---: | --- |
| 1 | Post-purchase email |
| 2 | Delivery |
| 3 | Website |
| 4 | Customer support |
| 5 | Product unpacking |
| −1 | Unknown |

The five names match the Q8 choices in the survey contract. The `-1 Unknown` member is a Kimball-style default, but `fact_survey_response` inner-joins on the name, so an unseen touchpoint drops the response instead of mapping to `-1` (F19). The row-count reconciliation then fails the build, so the drop is loud, not silent. The marts use the literal `'Unknown'` for churn rows with no survey, which is a different path.

### `dim_survey`

One row: `1, Customer Satisfaction Survey, synthetic, nps 0–10, ratings 1–5`. `fact_survey_response` attaches every response to this row by name. A second instrument would need a survey identifier on the export.

### `dim_theme`

| theme_key | theme_code | theme_name |
| ---: | --- | --- |
| 1 | delivery | Delivery |
| 2 | quality | Quality |
| 3 | value | Value |
| 4 | support | Support |
| 5 | website | Website |
| 6 | returns | Returns |
| 7 | other | Other |

The generator's seed taxonomy is different (`delivery`, `product_quality`, `value_for_money`, `support`, `website`, `loyalty`). The fact keeps the seed on `seed_theme_code` as text, not as a key, because there's no agreed mapping between the two lists. See [COMMENT_CLASSIFICATION.md](COMMENT_CLASSIFICATION.md).

## 5. `dim_date`

| Column | Example (2010-06-01) |
| --- | --- |
| `date_key` | 20100601 |
| `full_date` | 2010-06-01 |
| `calendar_year`, `calendar_quarter`, `calendar_month` | 2010, 2, 6 |
| `month_name`, `day_name` | June, Tuesday |
| `day_of_month`, `iso_day_of_week` | 1, 2 |
| `is_weekend` | false |

The spine runs from the earlier of 2009-01-01 and the first observed date to the later of 2012-12-31 and the last observed date. Observed dates are invoice dates and survey start and recorded dates. The full Online Retail II range (1 December 2009 to 9 December 2011) fits inside the default bounds. There's no fiscal calendar, holiday flag, or retail week. A UK retailer would usually want a 4-4-5 retail calendar and bank holidays.

## 6. Recommended additions

| Addition | Why |
| --- | --- |
| Event-time check on every Type 2 join (F1) | Detects drift the current tests miss |
| History-based customer versions (F14) | Correct country for invoices inside one file |
| `product_type` on `dim_product` | Exclude postage, adjustments, and fees from revenue |
| `date_key` on `fact_churn_score` | Consistent time slicing |
| Retail calendar columns | Week-over-week CX reporting |
