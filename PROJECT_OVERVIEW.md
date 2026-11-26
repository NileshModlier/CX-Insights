# Project Overview

**CX Insights: a customer-experience analytics platform built as a portfolio project**

> **Evidence boundary.** All data is **synthetic**: a 14-line transaction fixture, a 4-response Qualtrics-format survey, 150 hand-written gold comments, and a 640-customer churn panel. The pipeline and tests were **re-run** on 25 November 2026. The Tableau workbook and the live LLM classifier have **not been run**. Business outcomes below are design goals, not measured results.

---

## 1. Problem

A retailer collects purchase history in one system and customer feedback in another. That split causes four recurring failures:

| Failure | Consequence |
| --- | --- |
| NPS is reported without the purchase that prompted the survey | Nobody can say which experience drove the score |
| Free-text comments are read by hand, if at all | Themes are anecdotes, not counts |
| Churn is noticed after the customer has gone | Retention work starts too late |
| Survey and sales numbers use different clocks and customer definitions | Two dashboards disagree, and trust drops |

## 2. What the platform does

```mermaid
flowchart LR
  A[Purchase history] --> W[(One warehouse<br/>one customer, one clock)]
  B[Survey export] --> W
  C[Comment themes] --> W
  D[Churn scores] --> W
  W --> E[NPS and CSAT]
  W --> F[Experience drivers]
  W --> G[Themes and review queue]
  W --> H[Churn risk]
```

| Capability | Design rule | Status |
| --- | --- | --- |
| Survey from transactions | A response only sees invoices dated at or before its start | Run, Tested |
| Customer history | Country is a Type 2 attribute. Facts pick the version current at the event time | Run, Tested. Gaps F1 and F14 |
| Idempotent loads | Byte checksum per file, business hash per row, conflict-free inserts | Run, Tested |
| Data quality in the build | Error rules fail the build. Warnings are recorded | Run, Tested. Gaps F4, F6, F7 |
| Theme classification | Two prompts must agree with confidence ≥ 0.6, otherwise review | Code Tested. Live call **Not run** |
| Churn scoring | Features at the score date. Train and test on different cutoffs | Run, Synthetic |
| Dashboards | Five views and five shared filters | Browser Run. Tableau **Not run** |

## 3. Stakeholders and the questions they ask

| Persona | Question | Where it's answered |
| --- | --- | --- |
| CX lead | Is NPS moving, and for which touchpoint? | NPS Overview, CSAT Analysis |
| Operations manager | Which experience dimension is weakest? | Drivers |
| Voice-of-customer analyst | What are customers complaining about, and which labels need a person? | Themes, `marts.theme_review_queue` |
| Retention manager | Which customers are most likely not to buy again in 90 days? | Churn Risk |
| Data engineer | Did today's load duplicate anything, and did the build pass? | `ops.load_log`, `dq.*` |
| Reviewer or auditor | Can I trust these numbers? | [DATA_QUALITY.md](DATA_QUALITY.md), [MODEL_CARD.md](MODEL_CARD.md) |

## 4. Phases

The repository was built in six phases. Each phase has its own working paper.

| Phase | Deliverable | Working paper | Status |
| --- | --- | --- | --- |
| M1 Data sources | Online Retail II contract, survey contract, leakage-free generator, 16 generator tests | `docs/data-sources.md` | Run, Tested |
| M2 Warehouse | Loader, dbt layers, star schema, Type 2 customer, incremental facts | `docs/warehouse.md` | Run, Tested |
| M3 Data quality | Rule catalogue, exceptions, reconciliation, run history, injected failures | `docs/data-quality.md` | Run, Tested |
| M4 Comment themes | Seven-theme taxonomy, two prompts, schema, review queue, 150-comment gold set | `ml/themes/eval.md` | Code Tested. Live call Not run |
| M5 Churn | Temporal split, three models, fixture scores | `ml/churn/model_card.md`, `ml/churn/results.md` | Run, Synthetic |
| M6 Dashboards | Two BI marts, browser viewer, Tableau workbook, demo script | `docs/demo-script.md` | Browser Run. Tableau Not run |

## 5. Scope

| In scope | Out of scope |
| --- | --- |
| Batch file loads into PostgreSQL | Streaming, CDC from a source database |
| One survey instrument (Customer Satisfaction Survey, Q1–Q9) | Multiple surveys, survey design in Qualtrics |
| Seven comment themes | Sentiment modelling from text (sentiment comes from NPS bands) |
| 90-day churn probability | Uplift modelling, intervention design |
| Local viewer and a Tableau workbook | Tableau Server publishing, row-level security |
| Synthetic demo data | Real customer data, personal data (names, emails, IPs are left blank) |

## 6. Numbers at a glance

| Measure | Value | Source |
| --- | --- | --- |
| Fixture sales lines | 14 (11 trading days, 5 customers plus 1 guest line, 6 products) | Run |
| Survey responses | 4 (customers 90001–90004) | Run |
| NPS / mean CSAT | −25 / 3.75 | Run |
| dbt nodes | 32 models, 4 seeds, 1 snapshot, 243 tests, 6 sources | `manifest.json` |
| dbt build | 279 pass, 1 warn, 0 error | Run |
| Python tests | 46 (45 pass on Linux. 1 line-ending failure) | Run |
| Gold comments | 150 across 7 themes (21–22 each) | `ml/themes/gold.csv` |
| Churn panel | 640 customers, train churn 0.308, test churn 0.430 | `ml/churn/metrics.json` |
| Primary churn model | Logistic regression: PR-AUC 0.834, ROC-AUC 0.810, ECE 0.067 | Run, Synthetic |
| Source size | About 4,000 lines of Python, 1,400 lines of Python tests, 1,140 lines of dbt SQL, 690 lines of YAML | Count |

## 7. Design principles

1. **One clock.** Every derived value names the timestamp it was true at: survey start, score date, or invoice time.
2. **Load once, prove it.** A repeated file inserts nothing, and the load log says so.
3. **Fail the build, not the dashboard.** Error rules stop `dbt build`, and downstream marts are skipped rather than refreshed with bad rows.
4. **A model proposes, a rule disposes.** The classifier publishes a theme only when two prompts agree with enough confidence. Everything else waits for a person.
5. **Keep every model's score.** The fact table stores all three churn models, so a reviewer can see when they disagree.
6. **Say what isn't measured.** No live theme accuracy and no Tableau screenshot are claimed.

## 8. What a production version would add

| Area | Addition |
| --- | --- |
| Data | Load the real Online Retail II workbook (1,067,371 lines). Connect to a real Qualtrics export without the generator manifest (F5) |
| Warehouse | Re-key facts on late-arriving dimension changes (F1). A quarantine path for bad rows (F8) |
| Review loop | Load reviewer decisions back as a new classification version (F2) |
| Quality | Record failed runs (F4). Fix the two landing-match tests (F6) |
| Models | A validation window, confidence intervals, recalibration (F10, F11). A stored live theme score (F9) |
| BI | A true NPS calculation and global filters in Tableau (F3). Minimum-n suppression (F15) |
| Operations | Orchestration (Airflow, Dagster, or dbt Cloud), alerting on `dq_run_history`, secrets management |
