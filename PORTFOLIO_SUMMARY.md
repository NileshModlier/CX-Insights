# Portfolio Summary

**CX Insights · Nilesh P Raghavan**

> **Evidence boundary.** Portfolio project on **synthetic** data: a 14-line transaction fixture, a 4-response Qualtrics-format survey, and a 640-customer churn panel. The pipeline was re-run and reproduced on 25 November 2026. The Tableau workbook has never been opened, no live LLM score exists, and nothing is deployed.

---

## The problem

Survey feedback and purchase history live in different systems, so "why did NPS drop?" and "who will stop buying?" are answered from different numbers and different clocks.

## What I built

A PostgreSQL and dbt warehouse that puts purchases, survey responses, comment themes, and churn scores on one customer key and one timeline, with five filtered dashboards on top.

```mermaid
flowchart TD
  A[Transactions + Qualtrics-format survey] --> B[Idempotent Python loader<br/>file checksum · row hash · load log]
  B --> C[dbt star schema<br/>Type 2 customer · 4 incremental facts]
  C --> D[Data quality in the build<br/>243 tests · 8-rule catalogue]
  C --> E[Two-prompt LLM theme classifier<br/>strict JSON · review queue]
  C --> F[Churn models on a temporal split]
  D --> G[Five dashboards: NPS · CSAT · Drivers · Themes · Churn Risk]
  E --> G
  F --> G
```

## Engineering choices worth discussing

| Choice | Why it matters |
| --- | --- |
| SHA-256 per file and a business hash per row (with an occurrence count) | Re-running a load inserts nothing. Real duplicate lines still survive |
| `load_id` as the incremental high-water mark | Late-arriving data with old dates is never missed |
| Type 2 customer converted from snapshot time to invoice time | A survey reports the country the customer had when they answered |
| Survey generator that can't see the future | Every synthetic answer is replayable from its snapshot and seed |
| Errors fail the build, returns only warn | Dashboards stay on the last good data, and legitimate returns don't block a load |
| All churn models stored side by side | The dashboard shows when models disagree, as they do on the fixture |

## Evidence

| Measure | Result |
| --- | --- |
| dbt build (fresh database) | **279 pass, 1 warn, 0 error** across 280 nodes |
| Repeat load | **0 rows inserted** |
| Python tests | 46 tests. 45 pass on Linux, 1 line-ending failure |
| Fixture dashboard | 4 responses, NPS −25, CSAT 3.75 |
| Churn (synthetic holdout, 640 customers) | Logistic regression PR-AUC 0.834, ROC-AUC 0.810, ECE 0.067 |
| Gold set | 150 hand-labelled comments ready for evaluation. No live score claimed |

## What my own review found

I probed the build and recorded 28 findings. The most instructive:

- **A late-arriving country change doesn't re-key existing facts.** A survey kept the wrong customer version, and all 280 checks still passed.
- **Reviewer corrections can't be reloaded,** because the loader ignores conflicting keys.
- **The Tableau "Mean NPS" field averages scores** (7.5) instead of computing NPS (−25).
- **A failing build doesn't record itself** in the run history.
- **Logistic regression and the recency rule are statistically tied.** The "best model" margin is 0.001 PR-AUC.

Each has a fix in [PROJECT_COMPLETION.md](PROJECT_COMPLETION.md).

## Skills shown

`Dimensional modelling` · `Type 2 SCD` · `dbt (incremental, snapshots, tests)` · `PostgreSQL` · `Idempotent ingestion` · `Data quality engineering` · `Synthetic data without leakage` · `LLM structured outputs` · `Churn modelling and calibration` · `BI metric design` · `Honest technical writing`

## Read next

[README](README.md) · [STAR_SCHEMA](STAR_SCHEMA.md) · [INCREMENTAL_ETL](INCREMENTAL_ETL.md) · [CHURN_MODEL](CHURN_MODEL.md) · [INTERVIEW_GUIDE](INTERVIEW_GUIDE.md)

**Author:** Nilesh P Raghavan · [GitHub](https://github.com/NileshModlier)
