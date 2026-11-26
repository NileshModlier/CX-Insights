# Star Schema

**Four facts, six dimensions, one bus matrix**

> **Evidence boundary.** The schema is **built** by dbt and was queried on 25 November 2026 against the **synthetic** fixture. Example query results are from that run. The design commentary is the architect's view, and the gaps are shown by probes run for this documentation.

---

## 1. Entity-relationship diagram

```mermaid
erDiagram
    dim_customer ||--o{ fact_sales_line : "version at invoice"
    dim_product  ||--o{ fact_sales_line : "stock code"
    dim_date     ||--o{ fact_sales_line : "invoice date"
    dim_customer ||--o{ fact_survey_response : "version at survey start"
    dim_survey   ||--o{ fact_survey_response : "instrument"
    dim_touchpoint ||--o{ fact_survey_response : "touchpoint"
    dim_date     ||--o{ fact_survey_response : "survey start date"
    fact_survey_response ||--|| fact_comment_theme : "response_id"
    dim_theme    ||--o{ fact_comment_theme : "classified theme"
    dim_customer ||--o{ fact_comment_theme : "customer_key"
    dim_date     ||--o{ fact_comment_theme : "date_key"
    dim_customer ||--o{ fact_churn_score : "version at score date"
    dim_customer {
        text customer_key PK
        text customer_id
        text country
        bigint version_number
        timestamp effective_from
        timestamp effective_to
        boolean is_current
    }
    fact_survey_response {
        text response_id PK
        text customer_key FK
        int touchpoint_key FK
        int date_key FK
        int survey_key FK
        int nps
        int csat
    }
    fact_sales_line {
        text line_hash PK
        text customer_key FK
        text product_key FK
        int date_key FK
        int quantity
        numeric line_revenue
        boolean is_cancellation
    }
    fact_comment_theme {
        text response_id PK
        int theme_key FK
        text seed_theme_code
        numeric confidence
        text review_status
    }
    fact_churn_score {
        text customer_id PK
        timestamp score_date PK
        text model_name PK
        text customer_key FK
        numeric churn_probability
    }
```

`fact_churn_score` has no `date_key`. It joins to time through `score_date` directly.

## 2. Bus matrix

| Fact (business process) | `dim_customer` | `dim_date` | `dim_product` | `dim_touchpoint` | `dim_survey` | `dim_theme` |
| --- | :---: | :---: | :---: | :---: | :---: | :---: |
| `fact_sales_line` (purchasing) | ✓ (nullable for guests) | ✓ invoice | ✓ | | | |
| `fact_survey_response` (feedback) | ✓ | ✓ survey start | | ✓ | ✓ | |
| `fact_comment_theme` (comment coding) | ✓ | ✓ survey start | | | | ✓ (nullable) |
| `fact_churn_score` (risk scoring) | ✓ | (timestamp only) | | | | |

`dim_customer` and `dim_date` are **conformed**. They mean the same thing in every fact, so a query can drill across purchases, feedback, and risk for one customer version.

## 3. Grain statements

| Fact | Grain, in one sentence |
| --- | --- |
| `fact_sales_line` | One row per invoice line as it appeared in a source file, identified by `line_hash` |
| `fact_survey_response` | One row per completed survey response, dated on its start time |
| `fact_comment_theme` | One row per survey response that has a classification record, carrying the published theme or none |
| `fact_churn_score` | One row per customer, score timestamp, and model |

## 4. Why a star

| Decision | Reason | Trade-off |
| --- | --- | --- |
| Kimball star, not a normalised model | Two BI tools and analysts query it. Joins are one hop. Grain is explicit | Some attributes repeat (`customer_id` sits on facts next to `customer_key`) |
| Separate feedback and purchase facts | Different grains and clocks. Combining them would fan out | A cross-process question needs drill-across, not one join |
| Comment theme as its own fact | Classification is a separate event with its own lineage (model name, prompts, review status) | 1:1 with the response fact today |
| Churn score as a fact, not a customer attribute | Scores are dated and multi-model. A Type 1 attribute would lose history and disagreement | Dashboard must pick a model |
| Flattened marts on top | Tableau and the browser viewer need one wide table per view | Marts are rebuilt in full on every run |

## 5. Join pattern for a Type 2 dimension

Facts resolve the customer version once, at insert time:

```sql
left join core.dim_customer as customers
    on customers.customer_id = responses.customer_id
   and responses.start_date >= customers.effective_from
   and responses.start_date <  customers.effective_to
```

Marts then join on `customer_key` only:

```sql
left join core.dim_customer as customers
    on customers.customer_key = responses.customer_key
```

The half-open interval (`>=` and `<`) means an event exactly on a boundary belongs to the newer version, and no event matches two versions. `assert_customer_versions_do_not_overlap` and `assert_one_current_customer_version` check the dimension side.

## 6. Example drill-across queries

NPS by country, using the customer's country at the survey (**Run** on the fixture):

```sql
select c.country,
       count(*) as responses,
       round(100.0 * (count(*) filter (where r.nps >= 9)
                    - count(*) filter (where r.nps <= 6)) / count(*), 1) as nps
from core.fact_survey_response r
left join core.dim_customer c on c.customer_key = r.customer_key
group by c.country
order by c.country;
```

| country | responses | nps |
| --- | ---: | ---: |
| France | 1 | −100.0 |
| Germany | 1 | 0.0 |
| United Kingdom | 2 | 0.0 |

Net revenue before and after each customer's survey (drill-across on the conformed customer):

```sql
with s as (select customer_id, min(start_date) as surveyed_at
           from core.fact_survey_response group by 1)
select f.customer_id,
       sum(f.line_revenue) filter (where f.invoice_date <  s.surveyed_at) as revenue_before,
       sum(f.line_revenue) filter (where f.invoice_date >= s.surveyed_at) as revenue_after
from core.fact_sales_line f
join s using (customer_id)
group by f.customer_id;
```

| customer_id | revenue_before | revenue_after |
| --- | ---: | ---: |
| 90001 | 133.80 | −133.80 |
| 90002 | 15.00 | |
| 90003 | 53.10 | |
| 90004 | 25.50 | |

Customer 90001 answered NPS 8 on 13 June and then returned the whole order on 15 July. That pattern is only visible when feedback and purchases share a customer key and a clock.

## 7. Dimension roles

| Role | How it's modelled |
| --- | --- |
| Invoice date and survey start date | The same `dim_date`, keyed by `date_key` on each fact. No views are needed, because each fact has one date role |
| Order date on a survey | Kept as `order_date` (timestamp) on `fact_survey_response`, not keyed |
| Focal invoice of a survey | Degenerate dimension `invoice` on `fact_survey_response` |
| Invoice on a sales line | Degenerate dimension `invoice` on `fact_sales_line` |
| Review status, sentiment, model name | Low-cardinality attributes kept on `fact_comment_theme`. A junk dimension would be the textbook alternative |

## 8. Gaps in the star

| ID | Gap | Effect | Fix |
| --- | --- | --- | --- |
| F1 | Facts are incremental, so `customer_key` isn't re-resolved when a later load inserts a version boundary before an existing event | Shown by a probe: after a 5 October 2010 France line for customer 90003 is loaded, version 1 (United Kingdom) ends on 5 October, but the 8 October survey still points at version 1. All 280 checks still pass | Re-key affected customers' facts in a post-hook, or resolve `customer_key` in the marts. Add a test that every fact's event time falls inside its version interval |
| F14 | A country change inside one file yields one version | Customer 90002's March 2010 United Kingdom invoices show France | Build versions from invoice history, not from the snapshot of the current row |
| F19 | `dim_touchpoint` has a `-1 Unknown` member, but the fact uses an inner join | An unseen touchpoint drops the response. Reconciliation then fails the build | Map unknown names to `-1` with a warning rule |
| — | No `date_key` on `fact_churn_score` | Slicing scores by calendar attributes needs a cast | Add `date_key` from `score_date` |
