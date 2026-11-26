# Dashboards

**Five views over two marts: the browser viewer that was run, and the Tableau workbook that wasn't**

> **Evidence boundary.** The browser viewer (`python -m bi`) reads the marts built on 25 November 2026, and its metric functions are covered by 3 tests. The values below come from those marts on **synthetic** fixture data (4 responses, 6 scores). The Tableau workbook `tableau/CX Insights.twb` was written as XML and has **never been opened in Tableau Desktop**. Its contents are described from the XML. No screenshot exists.

---

## 1. The five views

| View | Question | Measures | Browser | Tableau sheet |
| --- | --- | --- | --- | --- |
| NPS Overview | How loyal are respondents, and is it moving? | Responses, **NPS**, segment mix, NPS by month | Run | `NPS by segment`: response count by segment. **No NPS measure** |
| CSAT Analysis | Which touchpoint is least satisfying? | Mean CSAT, responses by touchpoint | Run | `CSAT by touchpoint`: mean CSAT bars |
| Drivers | Which experience dimension is weakest? | Mean of delivery, quality, value, support, website ratings | Run | `Driver ratings`: five averages |
| Themes | What are comments about, and what needs review? | Theme counts, review status counts | Run | `Themes`: response count by theme |
| Churn Risk | Who is least likely to buy again in 90 days? | Probability per customer for the selected model, mean probability | Run | `Churn probability`: customer × model bars. **No model selector** |

## 2. Metric definitions

| Metric | Definition | Grain rule |
| --- | --- | --- |
| Responses | `count(response_id)` | Additive |
| NPS | `(promoters − detractors) ÷ responses × 100`. Promoter 9–10, Passive 7–8, Detractor 0–6 | Recompute from counts at every level. **Never average NPS values** |
| Mean CSAT | `avg(csat)` on 1–5 | Weighted by responses when rolling up |
| Driver rating | `avg(<rating>)` on 1–5 | As above |
| Theme count | Responses by classified theme. `unknown` when no theme was published | Pending themes are included. Filter on `review_status` for accepted only |
| Churn probability | Per customer, score date, and model | Mean is the expected churn rate for the selection, within one model and one score date |
| Customer segment (survey) | NPS band of the response | — |
| Customer segment (churn) | NPS band of the latest survey at or before the score date, else `Unscored` | — |

## 3. Data contracts

### `marts.mart_bi_survey` (one row per response)

`response_id`, `customer_id`, `country`, `touchpoint`, `survey_date`, `survey_month` (`YYYY-MM`), `theme`, `theme_name`, `customer_segment`, `nps`, `csat`, `delivery_rating`, `product_quality`, `value_for_money`, `support_quality`, `website_experience`, `sentiment`, `review_status`, `has_comment`.

### `marts.mart_bi_churn` (one row per customer, score date, model)

`customer_id`, `score_date`, `score_month`, `model_name`, `country`, `touchpoint`, `theme`, `customer_segment`, `churn_probability`, `recency_days`, `frequency`, `monetary_value`, `cancellation_rate`, `latest_nps`, `latest_csat`, `detractor_flag`, `negative_theme_count`.

Both marts expose the same five filter columns (`country`, `touchpoint`, a month, `theme`, `customer_segment`). That's what lets one filter bar drive both. dbt tests require these columns to be non-null and the segments and model names to be in their accepted lists.

## 4. Browser viewer (Run)

```mermaid
sequenceDiagram
  participant U as Browser (index.html)
  participant S as bi.server (ThreadingHTTPServer, 127.0.0.1:8765)
  participant DB as PostgreSQL marts
  U->>S: GET /api/filters
  S->>DB: select * from both marts
  S-->>U: option lists (union of both marts)
  U->>S: GET /api/survey?country=Germany&theme=delivery
  S->>DB: select * from marts.mart_bi_survey where country = :country and theme = :theme
  S-->>U: rows + survey_summary (NPS, CSAT, drivers, counts)
  U->>S: GET /api/churn?model=gradient_boosting
  S->>DB: select * from marts.mart_bi_churn
  S-->>U: rows for the model + churn_summary
```

| Property | Implementation |
| --- | --- |
| Filters | Country, Touchpoint, Time (one month), Theme, Customer Segment on every view. Model on Churn Risk (default `logistic_regression`) |
| SQL safety | Filter **values** are bound parameters. Column names come from a fixed whitelist |
| Measures | Computed in `bi/metrics.py` from the returned rows. `nps()` uses the promoter-minus-detractor formula |
| Errors | Database errors return HTTP 503 with the first line of the message |
| Binding | `127.0.0.1` only, with no authentication. A local viewer, not a server |
| Tests | `test_fixture_nps_is_negative_twenty_five`, `test_csat_mean`, `test_summary_uses_the_filtered_rows_only` |

## 5. Fixture walkthrough (Run)

| Filter | Responses | NPS | Mean CSAT |
| --- | ---: | ---: | ---: |
| None | 4 | −25 | 3.75 |
| Segment = Passive | 3 | 0 | 4.00 |
| Country = Germany | 1 | 0 | 4.00 |
| Theme = delivery | 1 | −100 | 3.00 |
| Country = Germany and Theme = delivery | 0 | — | — |

| Driver (all 4) | Mean |
| --- | ---: |
| Delivery | 3.75 |
| Quality | 3.75 |
| Value | 4.00 |
| Support | 3.75 |
| Website | 4.00 |

Themes: `other` 3 (1 accepted, 2 pending, both blank comments), `delivery` 1 (accepted). Review status: 2 accepted, 2 pending.

Churn Risk, logistic regression: 90001 (United Kingdom, Unscored) 18.0%, 90002 (France, Detractor, delivery) 13.7%. Gradient boosting: 9.9% and 29.6%.

**Small samples (F15).** Every number above rests on one to four responses. "Theme = delivery → NPS −100" is one person. Production dashboards should suppress NPS below a minimum n (commonly 30) or show it with an interval and the n beside it.

## 6. Tableau workbook (Not run)

| Element | Content from the XML |
| --- | --- |
| Format | `.twb`, version 18.1, source build 2024.2.0 |
| Data source "Survey" | PostgreSQL `localhost:5435`, database `cx_insights`, user `cx`. Custom SQL `select * from marts.mart_bi_survey`. Live connection |
| Data source "Churn" | Same server. Custom SQL `select * from marts.mart_bi_churn` |
| Calculated fields | `Responses = COUNT([response_id])`, **`Mean NPS = AVG([nps])`**, `Mean CSAT = AVG([csat])`, `Mean Churn Probability = AVG([churn_probability])` |
| Worksheets | NPS by segment · CSAT by touchpoint · Driver ratings · Themes · Churn probability (all bar marks) |
| Dashboards | NPS Overview · CSAT Analysis · Drivers · Themes · Churn Risk |
| Filters | Five filter zones (country, touchpoint, survey_month, theme, customer_segment), **on NPS Overview only**. The worksheets have no matching `<filter>` elements |
| Parameters | None. No model selector |

### Differences from the browser (F3)

| Topic | Browser | Tableau workbook |
| --- | --- | --- |
| NPS | −25 (promoters − detractors) | `Mean NPS` would show **7.5** (average score). No sheet shows NPS |
| Filters | All five on every view | Only on NPS Overview. Other dashboards are unfiltered |
| Churn model | Switch, default LR | All three models shown side by side |
| Verified | Run and tested | Never opened. Whether Tableau accepts the hand-written filter zones is unknown |

### Recommended Tableau fixes

```text
// Promoters, detractors, NPS (row-level flags, aggregated at any level)
[Is Promoter]  = IF [nps] >= 9 THEN 1 ELSE 0 END
[Is Detractor] = IF [nps] <= 6 THEN 1 ELSE 0 END
[NPS]          = (SUM([Is Promoter]) - SUM([Is Detractor])) / COUNT([response_id]) * 100

// Minimum-n guard
[NPS (shown)]  = IF COUNT([response_id]) >= [Min Responses] THEN [NPS] END

// Model selector
Parameter [Model]: string list recency_rule | logistic_regression | gradient_boosting, default logistic_regression
[Model Match]  = [model_name] = [Model]        // filter to TRUE on Churn probability
```

| Change | Why |
| --- | --- |
| Rename `Mean NPS` to `Mean Likelihood to Recommend`, or delete it | It isn't NPS |
| Apply the five filters to all worksheets using related data sources | Filters work across Survey and Churn when the fields are related |
| Relate the two data sources on `country`, `touchpoint`, `theme`, `customer_segment` | Cross-source filtering |
| Connect to the tables instead of `select *` Custom SQL | Tableau treats Custom SQL as a subquery and can't simplify it as well |
| Use an extract for sharing, live for development | Faster dashboards and no database credentials for viewers |
| Add `n` labels and a sample-size caption | Honest small-sample reporting |
| Validate against the browser | Open the workbook and check that unfiltered totals match: 4 responses, NPS −25, CSAT 3.75 |

## 7. Accessibility and design notes

| Practice | Recommendation |
| --- | --- |
| Colour | Use one diverging palette for NPS segments (detractor to promoter), colour-blind safe. Don't use red and green alone |
| Labels | Direct labels on bars. Avoid legends where possible |
| Sorting | Sort touchpoints and themes by the measure, not alphabetically |
| Text | Each dashboard has a one-line title that states the question |
| Mobile | The browser viewer is one HTML page. A Tableau phone layout isn't defined |
