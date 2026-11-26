# Project Completion Report

**CX Insights · status at 25 November 2026**

> **Evidence boundary.** "Complete" here means **built, re-run, and tested on synthetic data**. It doesn't mean deployed, used by a business, or validated on real customers. The Tableau workbook hasn't been opened in Tableau. No language model has classified a comment. Ollama, listed in the brief, isn't referenced in the code.

---

## 1. Summary

| Dimension | Status |
| --- | --- |
| Phases M1–M6 | Delivered in source |
| Warehouse | Fresh build reproduced exactly: **279 pass, 1 warn, 0 error** (280 nodes). A repeat load inserts 0 rows |
| Python tests | **46 tests: 45 pass on Linux.** 1 fails only on Windows line endings in a checked-in file, and passes once they're normalised |
| Churn | `python -m ml.churn` reproduces `metrics.json` to 1e-16 and the score file exactly |
| Theme classifier | Code tested with stubs. **No live score** |
| Tableau | Workbook XML only. **Never opened** |
| Review findings | **28**: 5 high, 11 medium, 12 low |
| Readiness | Strong portfolio piece. Not ready for real data until F1, F2, F3, F5, and F9 are addressed |

## 2. Brief reconciled with the repository

| Brief item | Repository evidence | How the documents state it |
| --- | --- | --- |
| "Customer Experience Analytics Platform" | Warehouse, five views, theme and churn pipelines | As built, on synthetic data |
| PostgreSQL | `postgres:16` in Compose, SQLAlchemy loader | Run (PostgreSQL 16.15) |
| dbt | 32 models, 4 seeds, 1 snapshot, 243 tests | Run (dbt-core 1.12.7. Recorded artefacts from 1.13.0b1) |
| Python | Generator, loader, ML, viewer. About 4,000 lines | Run, Tested |
| Tableau | `tableau/CX Insights.twb`, hand-written XML | **Not run.** "Mean NPS" is an average (F3) |
| Qualtrics exports | A generated file in Qualtrics CSV export format (three header rows, ImportIds, recode values) | Synthetic. Never exported from a Qualtrics account |
| scikit-learn | LogisticRegression, GradientBoostingClassifier, StandardScaler, metrics | Run (1.7.2) |
| Ollama | **Not in the repository.** The classifier calls any OpenAI-compatible endpoint, default `gpt-4o-mini` | Configurable by `CX_LLM_BASE_URL`. Not tried |

## 3. Verification performed

| Check | Method | Result |
| --- | --- | --- |
| Environment | PostgreSQL 16.15 on port 5435. Venv from `requirements.txt` (numpy 2.4.6, scikit-learn 1.7.2, dbt-core 1.12.7, dbt-postgres 1.11.0) | Matches the project's pins |
| Python suite | `python -m unittest discover -s tests` | 46 run. 45 pass. 1 line-ending failure (F16) |
| First load and build | README command on an empty database | 14/4/4/4/6 rows. `PASS=279 WARN=1 ERROR=0` |
| Repeat load | Same command again | All `skipped_duplicate`. Same build result |
| Marts | SQL on `mart_bi_survey` and `mart_bi_churn` | NPS −25, CSAT 3.75, 6 churn rows with the published probabilities |
| Churn reproduction | `python -m ml.churn` | Metrics equal to 1e-16. Scores byte-equal ignoring CRLF |
| Uncertainty | 2,000-sample bootstrap of test PR-AUC (computed for this documentation) | LR − rule: −0.008 to +0.011 |
| Probe: late dimension change | Load a 5 October France line for 90003 | 8 October survey keeps the UK version. All checks pass (F1) |
| Probe: reviewed classification | Load a corrected classification file | `inserted=0 skipped=4`. Fact unchanged (F2) |
| Probe: failing build | Land an NPS 11 response, then build | Marts skipped (good). No run-history row (F4). Bad row stays in the fact (F8) |
| Probe: landing-match test | Insert an extra fact line | Test as written returns 0 rows. Parenthesised returns 1 (F6) |
| Probe: negative quantity rule | Count `quantity < 0 and not is_cancellation` in staging | Always 0 (F7) |
| Tableau | Parsed the `.twb` XML | 2 Custom SQL sources, 4 calculations, 5 sheets, 5 dashboards, filter zones on 1 dashboard |
| Ollama | Ollama documentation | OpenAI-compatible `/v1` endpoint. `response_format` accepted. A placeholder API key is required but ignored |

## 4. Deliverables by phase

| Phase | Deliverable | Status |
| --- | --- | --- |
| M1 | Online Retail II contract, Qualtrics-format survey contract, leakage-free generator, validator | Run, Tested |
| M2 | Loader, dbt layers, star schema, Type 2 customer, incremental facts | Run, Tested |
| M3 | DQ rule catalogue, exceptions, reconciliation, run history, injected-failure test | Run, Tested |
| M4 | Taxonomy, two prompts, schema, review queue, 150-comment gold set, metrics | Code Tested. Live call Not run |
| M5 | Temporal churn split, three models, fixture scores, model card | Run, Synthetic |
| M6 | BI marts, browser viewer, Tableau workbook, demo script, showcase site | Browser Run. Tableau Not run. Showcase not built here |

## 5. Findings

Severity: **High** can make a published number wrong or block real data. **Medium** weakens a guarantee or a claim. **Low** is hygiene.

| ID | Sev. | Area | Finding | Recommendation | Detail |
| --- | --- | --- | --- | --- | --- |
| F1 | High | SCD | A late-arriving dimension change doesn't re-key facts already loaded. Shown by probe, and all checks still pass | Re-key affected facts, or resolve versions in marts. Add an event-in-interval test | [DIMENSIONS.md](DIMENSIONS.md) §2.4 |
| F2 | High | Review loop | Reviewed classifications can't be loaded (`ON CONFLICT DO NOTHING`) | Versioned classification key, latest wins | [INCREMENTAL_ETL.md](INCREMENTAL_ETL.md) §5 |
| F3 | High | BI | Tableau "Mean NPS" is `AVG([nps])`. Filters on 1 of 5 dashboards. No model selector. Never opened | True NPS calculation, global filters, model parameter, validate against the browser | [TABLEAU_DASHBOARDS.md](TABLEAU_DASHBOARDS.md) §6 |
| F4 | High | DQ | A failing `dbt build` doesn't write an ERROR row to `dq_run_history` | `on-run-end` hook, or always run the history model | [DATA_QUALITY.md](DATA_QUALITY.md) §5 |
| F5 | High | Facts | `fact_comment_theme` inner-joins the generator manifest. Real exports have none | Left join. Sentiment from NPS bands. Reconcile on classifications | [FACT_TABLES.md](FACT_TABLES.md) §4 |
| F6 | Medium | DQ | Set-operator precedence makes two landing-match tests miss extra rows | Parenthesise | [DATA_QUALITY.md](DATA_QUALITY.md) §5 |
| F7 | Medium | DQ | `negative_quantity` can't fire on pipeline data | Narrow the cancellation definition, or retire the rule | [DATA_QUALITY.md](DATA_QUALITY.md) §5 |
| F8 | Medium | DQ | Bad rows persist in incremental facts after a failed build | Quarantine pattern | [FACT_TABLES.md](FACT_TABLES.md) §6 |
| F9 | Medium | Themes | No live score. No tool to classify the gold set. Agreement and kappa exclude abstentions. Confidence uncalibrated | Gold-run adapter, coverage reporting, threshold sweep | [COMMENT_CLASSIFICATION.md](COMMENT_CLASSIFICATION.md) §6 |
| F10 | Medium | Churn | Primary model chosen on the test set. LR vs rule inside bootstrap noise | Validation cutoff. Report intervals | [CHURN_MODEL.md](CHURN_MODEL.md) §6 |
| F11 | Medium | Churn | Base-rate shift. LR under-predicts above 0.4 | Recalibrate on the latest window | [CHURN_MODEL.md](CHURN_MODEL.md) §6 |
| F12 | Medium | Themes | Blank comments published as `other`, inflating the Themes view | `no_comment` code, or filter on `has_comment` | [FACT_TABLES.md](FACT_TABLES.md) §4 |
| F13 | Medium | Churn | Features computed in Python from files, not the warehouse. `negative_theme_count` counts negative-sentiment surveys | SQL feature model | [CHURN_MODEL.md](CHURN_MODEL.md) §2 |
| F14 | Medium | SCD | A country change inside one file yields one version | Versions from invoice history | [DIMENSIONS.md](DIMENSIONS.md) §2.3 |
| F15 | Medium | BI | No minimum sample size for NPS or CSAT | Suppress below n, show n | [TABLEAU_DASHBOARDS.md](TABLEAU_DASHBOARDS.md) §5 |
| F16 | Medium | Portability | CRLF data files: 1 test fails on Linux, and checksums differ by OS | `.gitattributes` with `eol=lf` | [INCREMENTAL_ETL.md](INCREMENTAL_ETL.md) §5 |
| F17 | Low | Loader | Failed loads aren't logged | Log `failed` in a separate transaction | [INCREMENTAL_ETL.md](INCREMENTAL_ETL.md) §5 |
| F18 | Low | Loader | Inserted count from `count(*)` before and after: full scans, not concurrency-safe | `RETURNING` or the statement row count | [INCREMENTAL_ETL.md](INCREMENTAL_ETL.md) §7 |
| F19 | Low | Dimensions | `-1 Unknown` touchpoint unused. Unknown names are dropped | Map to `-1` with a WARN rule | [DIMENSIONS.md](DIMENSIONS.md) §4 |
| F20 | Low | Incremental | A classification arriving before its survey can be skipped for good | Per-source high-water marks, or left join plus retry | [INCREMENTAL_ETL.md](INCREMENTAL_ETL.md) §5 |
| F21 | Low | DQ | `fact_churn_score` not in FK or row-count rules | Add both | [DATA_QUALITY.md](DATA_QUALITY.md) §5 |
| F22 | Low | Churn | Counter-intuitive coefficient signs from collinearity | Don't present them as drivers. Simplify features | [CHURN_MODEL.md](CHURN_MODEL.md) §6 |
| F23 | Low | Churn | Same customers in train and test (out-of-time only) | Add a customer-disjoint check | [CHURN_MODEL.md](CHURN_MODEL.md) §4 |
| F24 | Low | Themes | Fixture prompt columns entered by hand | Label them in the file, or leave blank | [COMMENT_CLASSIFICATION.md](COMMENT_CLASSIFICATION.md) §5 |
| F25 | Low | Tooling | Recorded dbt artefacts from 1.13.0b1 (pre-release) | Pin a stable minor version | [INTERVIEW_GUIDE.md](INTERVIEW_GUIDE.md) Q195 |
| F26 | Low | Brief | Ollama is in the brief, not the code | Document the configuration, then smoke-test it | [COMMENT_CLASSIFICATION.md](COMMENT_CLASSIFICATION.md) §4 |
| F27 | Low | Parsing | Day-first date formats are tried before month-first, so `03/04/2010` is 3 April | Fix the format per source | `generator/transactions.py` |
| F28 | Low | Marts | Survey context tie-break in `mart_bi_churn` isn't deterministic for equal start times | Add `response_id` to the ordering | [INTERVIEW_GUIDE.md](INTERVIEW_GUIDE.md) Q106 |

### 5.1 Pattern

The pipeline is strong where it was tested by re-running: idempotency, reproducibility, and leakage control all hold. The high findings sit at **boundaries the tests didn't cross**: a dimension change between existing events (F1), data flowing back from people (F2), a second BI tool (F3), a failure path (F4), and real-world input without the generator's helper file (F5).

## 6. Readiness

| Gate | Criteria | Status |
| --- | --- | --- |
| Portfolio review | Reproducible, documented, honest | **Met** |
| Real Online Retail II data | Load the workbook. F1, F14, F16, and F27 addressed. Product type added | Not met |
| Real Qualtrics data | F5 fixed. `data_class` test updated deliberately. PII review. Comment redaction | Not met |
| Live theme classification | Gold run stored. Threshold swept. F2 fixed | Not met |
| Tableau publication | F3 fixed. Opened and reconciled with the browser | Not met |
| Production operation | Orchestrator, F4 and F8 fixed, alerting, secrets, backups of the snapshot | Not met |

## 7. Recommended next sprint

| Order | Item | Findings | Size |
| ---: | --- | --- | --- |
| 1 | Event-in-interval test, then a re-keying post-hook | F1 | Medium |
| 2 | Parenthesise the landing-match tests. `on-run-end` history hook | F6, F4 | Small |
| 3 | Versioned classifications and review reload | F2 | Medium |
| 4 | Make the manifest optional. Sentiment from NPS bands | F5 | Small |
| 5 | Fix NPS in Tableau, add global filters and the model parameter, open and reconcile | F3 | Medium |
| 6 | Gold-set classification run, with a hosted model and an Ollama model compared | F9, F26 | Medium |
| 7 | Validation cutoff, bootstrap intervals, recalibration | F10, F11 | Small |
| 8 | `.gitattributes`, failed-load logging, `RETURNING` counts | F16, F17, F18 | Small |

## 8. Documentation set

| Document | Purpose |
| --- | --- |
| [README.md](README.md) | Entry point, evidence tags, run commands, key gaps |
| [PROJECT_OVERVIEW.md](PROJECT_OVERVIEW.md) | Problem, personas, phases, scope, principles |
| [DATA_MODEL.md](DATA_MODEL.md) | Layers, inventory, keys, time, lineage, portability |
| [STAR_SCHEMA.md](STAR_SCHEMA.md) | ER diagram, bus matrix, grain, join patterns, example queries |
| [DIMENSIONS.md](DIMENSIONS.md) | Six dimensions, Type 2 detail, worked examples |
| [FACT_TABLES.md](FACT_TABLES.md) | Four facts, additivity, marts, bad-row behaviour |
| [INCREMENTAL_ETL.md](INCREMENTAL_ETL.md) | Loader controls, idempotency proof, incremental models, runbook |
| [DATA_QUALITY.md](DATA_QUALITY.md) | Test inventory, rule catalogue, gaps |
| [COMMENT_CLASSIFICATION.md](COMMENT_CLASSIFICATION.md) | Taxonomy, two-prompt design, review loop, evaluation plan |
| [CHURN_MODEL.md](CHURN_MODEL.md) | Label, features, panel, split, results, intervals, calibration |
| [TABLEAU_DASHBOARDS.md](TABLEAU_DASHBOARDS.md) | Five views, metric definitions, browser vs Tableau |
| [MODEL_CARD.md](MODEL_CARD.md) | Model cards for churn and the theme classifier |
| [INTERVIEW_GUIDE.md](INTERVIEW_GUIDE.md) | 275 questions |
| [PORTFOLIO_SUMMARY.md](PORTFOLIO_SUMMARY.md) | One-page summary |
| [RESUME_BULLETS.md](RESUME_BULLETS.md) | Accurate resume lines |
| [LINKEDIN_POST.md](LINKEDIN_POST.md) | Post drafts |
| PROJECT_COMPLETION.md | This report |

## 9. Sign-off

| Role | Name | Decision | Date |
| --- | --- | --- | --- |
| Author | Nilesh P Raghavan | Submitted for portfolio review | 25 November 2026 |
| Analytics engineering reviewer | | Pending | |
| Data science reviewer | | Pending | |
| BI reviewer (after opening the workbook) | | Pending | |

This is a portfolio project. The sign-off rows show which reviews a team would expect. None has been given.
