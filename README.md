# CX Insights

**A customer-experience warehouse that joins retail transactions to a Qualtrics-format survey, classifies comments into themes, scores churn risk, and serves five filtered dashboards.**

> **Evidence boundary.** Every dataset in this repository is **synthetic**. The transactions are a 14-line fixture in the UCI Online Retail II column layout. The UCI file itself is not included. The survey is a generated 4-response export in Qualtrics CSV format, not an export from a Qualtrics account. The churn model was trained on a 640-customer synthetic panel. The pipeline, dbt build, and Python tests were **re-run** for this documentation on 25 November 2026 against a local PostgreSQL 16. The Tableau workbook has **never been opened in Tableau**. No language model has been called on real or gold comments, and Ollama isn't referenced anywhere in the code. Nothing here is deployed.

| Tag | Meaning |
| --- | --- |
| **Run** | Executed and re-verified on 25 November 2026 (local PostgreSQL 16.15, dbt-core 1.12.7, Python 3.13) |
| **Tested** | Covered by the 46-test Python suite or the 243 dbt tests |
| **Synthetic** | Data invented for the demo: fixture, survey, gold comments, churn panel |
| **Not run** | In source but never executed: the Tableau workbook in Tableau, a live LLM classification, an Ollama endpoint |
| **Not built** | Named as future work |

`PostgreSQL 16` · `dbt Core` · `Python (re-run on 3.13)` · `SQLAlchemy` · `scikit-learn 1.7.2` · `Pydantic` · `Qualtrics CSV format` · `Tableau workbook (.twb)` · `OpenAI-compatible LLM client`

| 14 sales lines · 4 survey responses | 32 dbt models · 4 seeds · 1 snapshot · 243 tests | 280 dbt nodes: **279 pass, 1 warn, 0 error** | 46 Python tests |
|:---:|:---:|:---:|:---:|
| **NPS −25 · CSAT 3.75** (fixture) | **Churn PR-AUC 0.834** (synthetic holdout) | **150** hand-labelled gold comments | **0 rows** inserted on a repeat load |

---

## Contents

- [What it does](#what-it-does)
- [Architecture](#architecture)
- [Quick start](#quick-start)
- [What a run produces](#what-a-run-produces)
- [Where AI and ML sit](#where-ai-and-ml-sit)
- [Known gaps](#known-gaps)
- [Documentation map](#documentation-map)

## What it does

Survey feedback usually lives in one tool and purchase history in another, so "why did NPS drop?" and "who is about to leave?" get answered from different numbers. CX Insights puts both into one PostgreSQL star schema and holds every number to the same clock:

1. A survey can only see invoices dated before it started.
2. A churn feature can only see events at or before its score date.
3. A customer's country is the version that was current at the event time.

| Layer | What it does | Status |
| --- | --- | --- |
| Generator | Writes a Qualtrics-format export (three header rows) from transaction history, with no future leakage | Run, Tested, Synthetic |
| Loader | SHA-256 file checksums, row hashes, `ON CONFLICT DO NOTHING`, load log with watermarks | Run, Tested |
| dbt | Landing → raw → staging → snapshot → core star schema → marts, plus a `dq` schema | Run, Tested |
| Data quality | 8 catalogued rules, reconciliation, run history, injected-failure test | Run, Tested |
| Comment themes | Two prompts, strict JSON schema, Pydantic, review queue | Code Tested with fake clients. **Live call Not run** |
| Churn | Recency rule, logistic regression, gradient boosting on a temporal split | Run, Tested, Synthetic |
| Dashboards | Browser viewer (`python -m bi`) over two marts | Run, Tested |
| Tableau | `tableau/CX Insights.twb` over the same marts | **Not run** |

## Architecture

```mermaid
flowchart TD
  subgraph Sources
    TX[Transactions CSV / Online Retail II .xlsx]
    QX[Qualtrics-format survey export]
  end
  GEN[generator<br/>survey from visible history] --> QX
  TX --> GEN
  TX --> LD[pipeline.load<br/>checksum · line hash · load_log]
  QX --> LD
  TH[ml.themes<br/>two prompts → classification CSV] --> LD
  CH[ml.churn<br/>temporal split → score CSV] --> LD
  QX --> TH
  LD --> LAND[(landing + ops)]
  LAND --> DBT[dbt build<br/>raw → staging → snapshot → core → marts]
  DBT --> DQ[(dq schema<br/>rules · exceptions · counts · history)]
  DBT --> MARTS[(marts.mart_bi_survey<br/>marts.mart_bi_churn)]
  MARTS --> BI[python -m bi<br/>127.0.0.1:8765]
  MARTS -.not opened.-> TAB[Tableau workbook]
```

Detail: [DATA_MODEL.md](DATA_MODEL.md), [STAR_SCHEMA.md](STAR_SCHEMA.md), [INCREMENTAL_ETL.md](INCREMENTAL_ETL.md).

## Quick start

```bash
docker compose up -d                       # PostgreSQL 16 on localhost:5435, db cx_insights, user cx
pip install -r requirements.txt
python -m pipeline run \
  --transactions data/reference/transactions_fixture.csv \
  --survey data/inbox/customer_satisfaction_survey.csv \
  --manifest data/inbox/customer_satisfaction_survey_manifest.csv \
  --classifications data/inbox/comment_classification.csv \
  --churn-scores data/inbox/churn_score.csv
python -m bi                               # http://127.0.0.1:8765
python -m unittest discover -s tests -v    # 46 tests; warehouse tests need PostgreSQL
```

Rebuild the derived files:

```bash
python -m generator --transactions data/reference/transactions_fixture.csv --seed 42
python -m ml.churn                         # rewrites ml/churn/metrics.json and data/inbox/churn_score.csv
python -m ml.themes classify --survey data/inbox/customer_satisfaction_survey.csv --output <file>   # needs an API key
```

## What a run produces

**Run**, 25 November 2026, fresh database:

| Check | Result |
| --- | --- |
| First load | transactions 14/14, survey 4/4, manifest 4/4, classifications 4/4, churn scores 6/6 inserted |
| `dbt build` | `PASS=279 WARN=1 ERROR=0 SKIP=0 TOTAL=280`. The warning is three legitimate return lines |
| Second load of the same bytes | All five sources `skipped_duplicate`, 0 rows read, 0 inserted. Build result unchanged |
| Python suite | 46 tests. **45 pass on Linux. 1 fails** only because the checked-in `customer_satisfaction_survey_about.json` has Windows line endings. It passes once line endings are normalised (finding F16) |
| Churn experiment | `python -m ml.churn` reproduces `metrics.json` to 1e-16 and `churn_score.csv` exactly |

Fixture dashboard values: 4 responses, NPS −25 (0 promoters, 1 detractor), mean CSAT 3.75. Churn, logistic regression: customer 90001 0.180, customer 90002 0.137. Gradient boosting reverses the order (0.099 and 0.296). Details: [TABLEAU_DASHBOARDS.md](TABLEAU_DASHBOARDS.md), [CHURN_MODEL.md](CHURN_MODEL.md).

## Where AI and ML sit

| Component | Decides | Evidence |
| --- | --- | --- |
| Comment theme classifier | One of seven themes, via two prompts that must agree with confidence ≥ 0.6 | 15 unit tests, using fake clients rather than a model. The 150-comment gold set exists, but **no live model score is stored**. The 4 fixture labels were written by hand |
| LLM endpoint | Any OpenAI-compatible chat API. Default `gpt-4o-mini` at `api.openai.com` | Ollama can be targeted by setting `CX_LLM_BASE_URL`, but that **hasn't been run**, and the repository doesn't mention Ollama |
| Churn model | 90-day no-purchase probability. Logistic regression is primary by test PR-AUC | Synthetic 640-customer panel. LR and the recency rule are statistically indistinguishable (bootstrap, computed for this documentation) |
| Survey answers | Scores come from a fixed scenario rule over visible history, not a model | `generator/behavior.py` |

## Known gaps

The review found 28 findings, listed in [PROJECT_COMPLETION.md](PROJECT_COMPLETION.md). The five high-severity ones:

| ID | Gap | Shown by |
| --- | --- | --- |
| F1 | A late-arriving country change creates a new customer version but **doesn't re-key facts already loaded**, so a survey can point at the wrong version. All 280 checks still pass | Probe: customer 90003's 8 October survey stays United Kingdom after a 5 October France line arrives |
| F2 | A **reviewed theme can't be loaded**. The loader's `ON CONFLICT DO NOTHING` skips it, so the review queue has no way back | Probe: `inserted=0 skipped=4` |
| F3 | The Tableau field **"Mean NPS" is `AVG([nps])`** (7.5 on the fixture), not NPS (−25). Filters exist only on one of five dashboards, and there's no model selector | Workbook XML |
| F4 | A failing `dbt build` **doesn't record an ERROR row** in `dq.dq_run_history`. The test writes it with a separate `dbt run` | Probe |
| F5 | The comment-theme fact **inner-joins the generator's manifest** for sentiment. A real Qualtrics export has no manifest, so every theme row would drop | Model SQL |

## Documentation map

| Reader | Start with |
| --- | --- |
| Hiring manager or recruiter | [PORTFOLIO_SUMMARY](PORTFOLIO_SUMMARY.md) · [PROJECT_OVERVIEW](PROJECT_OVERVIEW.md) · [RESUME_BULLETS](RESUME_BULLETS.md) · [LINKEDIN_POST](LINKEDIN_POST.md) |
| Data architect | [DATA_MODEL](DATA_MODEL.md) · [STAR_SCHEMA](STAR_SCHEMA.md) · [DIMENSIONS](DIMENSIONS.md) · [FACT_TABLES](FACT_TABLES.md) |
| Data engineer | [INCREMENTAL_ETL](INCREMENTAL_ETL.md) · [DATA_QUALITY](DATA_QUALITY.md) |
| ML or NLP reviewer | [COMMENT_CLASSIFICATION](COMMENT_CLASSIFICATION.md) · [CHURN_MODEL](CHURN_MODEL.md) · [MODEL_CARD](MODEL_CARD.md) |
| BI developer | [TABLEAU_DASHBOARDS](TABLEAU_DASHBOARDS.md) |
| Interview preparation | [INTERVIEW_GUIDE](INTERVIEW_GUIDE.md) (275 questions) |
| Status and findings | [PROJECT_COMPLETION](PROJECT_COMPLETION.md) |
| Original working papers | [docs/architecture.md](docs/architecture.md) · [docs/warehouse.md](docs/warehouse.md) · [docs/data-quality.md](docs/data-quality.md) · [docs/metrics.md](docs/metrics.md) · [ml/themes/eval.md](ml/themes/eval.md) · [ml/churn/model_card.md](ml/churn/model_card.md) |

---

**Data attribution.** The transaction layout follows *Online Retail II* by Daqing Chen, UCI Machine Learning Repository ([doi:10.24432/C5CG6D](https://doi.org/10.24432/C5CG6D)), CC BY 4.0. That dataset isn't redistributed here, and the fixture must not be cited as Chen (2012).

**Author:** Nilesh P Raghavan · [GitHub](https://github.com/NileshModlier) · Portfolio project
