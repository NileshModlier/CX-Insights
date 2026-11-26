# Interview Guide

**275 questions for data engineering, SQL, dbt, Tableau, ML, and data warehouse interviews, answered from CX Insights**

> **Evidence boundary.** Every "In this project" answer points at code or a result in the repository. All data is **synthetic**. The pipeline, dbt build (279 pass, 1 warn, 0 error), and Python tests were **re-run** on 25 November 2026. The Tableau workbook has **never been opened**. No language model has classified a real or gold comment, and Ollama isn't in the code. Say this before an interviewer has to ask.

---

## How to use this guide

Each answer has two parts:

1. **Principle**: what a strong answer says regardless of project.
2. **In this project**: the evidence, with the file, query, or finding to point at.

| Section | Questions | Count |
| --- | --- | ---: |
| [A. Data Engineering](#a-data-engineering-q1q100) | Q1–Q100 | 100 |
| [B. SQL](#b-sql-q101q150) | Q101–Q150 | 50 |
| [C. dbt](#c-dbt-q151q200) | Q151–Q200 | 50 |
| [D. Tableau](#d-tableau-q201q225) | Q201–Q225 | 25 |
| [E. Machine Learning](#e-machine-learning-q226q250) | Q226–Q250 | 25 |
| [F. Data Warehouse](#f-data-warehouse-q251q275) | Q251–Q275 | 25 |
| **Total** | | **275** |

### The 60-second pitch

> "CX Insights joins retail transactions to a Qualtrics-format survey in a PostgreSQL star schema built with dbt. A Python loader makes every load idempotent: a byte checksum per file and a business hash per row, so a repeated load inserts nothing. A Type 2 customer dimension gives every survey the country the customer had at the time. Data-quality rules are part of the build, and it passes 279 checks with one expected warning. Comments go through a two-prompt LLM classifier with a strict schema and a review queue, and churn is scored on a temporal split. All the data is synthetic and the Tableau workbook was never opened. My own review found 28 issues, including a late-arriving dimension bug that every test missed, and I documented each with a fix."

---

## A. Data Engineering (Q1–Q100)

### Q1. Walk me through the architecture.

**Principle.** Start with the sources, then how data lands, transforms, is checked, and is served. Name the contract at each boundary.

**In this project.** Files (a transaction CSV or workbook, a Qualtrics-format survey, classification and churn CSVs) go through `pipeline.load` into `landing` and `ops.load_log`. `dbt build` runs raw views → staging views → snapshot → core star schema → marts, plus a `dq` schema. The browser viewer reads two marts, and so does the unopened Tableau workbook ([README.md](README.md)).

### Q2. Why land files in tables before transforming them?

**Principle.** Landing raw records separates "did we receive it" from "did we interpret it". Transformations can be rerun from landing without re-reading files, and every row keeps its lineage.

**In this project.** Landing tables hold one row per source record with a `load_id`. dbt never truncates them, so `--full-refresh` can rebuild every fact from landing.

### Q3. Why is `load_log` in an `ops` schema outside dbt?

**Principle.** Control metadata must outlive model rebuilds. If the tool that rebuilds models also owns the audit trail, a refresh can erase it.

**In this project.** `ops.load_log` is created by SQLAlchemy and only read by dbt through a source. A `dbt build --full-refresh` can't drop the checksum history.

### Q4. How do you detect a duplicate file?

**Principle.** Hash the bytes and keep a log of hashes that loaded successfully. Name, size, and modified time are unreliable.

**In this project.** SHA-256 over 1 MB chunks. If (`source_name`, `checksum`) already has status `loaded`, the loader writes a `skipped_duplicate` row and doesn't parse. The repeat load on 25 November recorded `skipped_duplicate` for all five sources and inserted 0 rows.

### Q5. What can go wrong with checksum deduplication?

**Principle.** Semantically identical files can differ in bytes (line endings, encoding, column order, re-exports with new timestamps), so a checksum is a fast path, not the only defence.

**In this project.** The checked-in data files have Windows CRLF endings. A Linux checkout of the same file would hash differently (F16). The row-level keys still prevent duplicate lines, which is why both layers exist.

### Q6. How do you identify a row when the source has no line id?

**Principle.** Build a deterministic business key from the columns that define the record, normalised, and hash it.

**In this project.** `line_hash` is SHA-256 over invoice, stock code, quantity, price to 6 decimals, timestamp, customer, trimmed country, and an occurrence number. Online Retail II has no line identifier.

### Q7. Why include an occurrence number in the hash?

**Principle.** Real files contain legitimate exact duplicates, such as the same item scanned twice on one invoice. Hashing only the business columns would collapse them.

**In this project.** The loader counts each identical tuple within a file (1, 2, …). Two identical lines in one invoice both load. The same lines in a later file produce the same hashes and are skipped (`test_repeated_business_tuple_gets_a_second_hash`).

### Q8. What do you get from `ON CONFLICT DO NOTHING`, and what does it cost?

**Principle.** It makes inserts idempotent without a pre-check. The cost is that legitimate updates to an existing key are silently ignored.

**In this project.** That cost shows up as F2. A reviewer's corrected classification loaded with `inserted=0 skipped=4`, and the fact didn't change. The fix is a versioned key (`response_id`, `review_version`) with "latest wins" in staging.

### Q9. What is the watermark here, and why isn't it the insert filter?

**Principle.** A watermark records how far a source has advanced. Using it as the only filter drops late-arriving records with old timestamps.

**In this project.** Each `loaded` row stores the file's latest business timestamp. The source watermark is the maximum over `loaded` rows, and a duplicate file doesn't move it. Inserts are filtered by key, not by watermark, so an older line in a new file still loads (`test_overlapping_file_inserts_only_new_lines`).

### Q10. How do you handle late-arriving facts?

**Principle.** Accept them, attach them to the right dimension version by event time, and make sure downstream incremental models pick them up by arrival, not by event date.

**In this project.** A late line gets a new `load_id`, so `load_id > max(load_id)` picks it up even when its invoice date is old. Its own `customer_key` is resolved correctly by interval. Existing facts aren't re-keyed if the late line moves a version boundary (F1, Q31).

### Q11. Why use `load_id` as the incremental high-water mark?

**Principle.** An arrival sequence is monotonic and independent of event time, so it never misses late data. It also gives lineage.

**In this project.** Every fact filters `load_id > (select coalesce(max(load_id),0) from {{ this }})`. Every fact row can be traced to a file in `ops.load_log`.

### Q12. What happens if the loader crashes in the middle of a file?

**Principle.** A file should load completely or not at all, so a retry starts clean.

**In this project.** One SQLAlchemy transaction covers the log row and all inserts for a file. A crash rolls back both, and the next run sees a new file.

### Q13. Failed loads aren't logged. Why does that matter?

**Principle.** An audit log that only records successes can't answer "what did we try and why did it fail".

**In this project.** Because the log row is inside the rolled-back transaction, a parsing error leaves no trace (F17). Fix: write a `failed` row with the error message in a separate transaction in an `except` block.

### Q14. How would you make two concurrent loaders safe?

**Principle.** Let the database enforce uniqueness rather than relying on read-then-write checks.

**In this project.** A partial unique index on (`source_name`, `file_checksum`) `where status = 'loaded'` stops two loaders both recording the same file as loaded. Row keys are primary keys. One weak spot: inserted counts come from `count(*)` before and after the insert, which is wrong under concurrency and scans the table (F18). Use `RETURNING` or the statement's row count.

### Q15. How do you prove a pipeline is idempotent?

**Principle.** Run it twice on the same input and compare every target, not just one count.

**In this project.** First run: 14/4/4/4/6 rows inserted. Second run: all five `skipped_duplicate`, 0 inserted, and the same 280-node build result. `test_incremental_load_scd_and_fact_consistency` asserts fact counts after a reload and an overlapping file.

### Q16. Why insert in batches of 2,000?

**Principle.** Batching cuts round trips while keeping statements below parameter limits and memory reasonable.

**In this project.** `BATCH_SIZE = 2000` rows per `INSERT … VALUES … ON CONFLICT DO NOTHING`. With 10 columns, that's 20,000 bound parameters, well under PostgreSQL's 65,535 limit per statement.

### Q17. How would you load the full 1-million-line workbook faster?

**Principle.** For bulk loads into PostgreSQL, `COPY` into a staging table and then a set-based `INSERT … SELECT … ON CONFLICT` is far faster than many `INSERT VALUES` statements.

**In this project.** Today it's about 534 batches plus two full-table counts per file. I'd stream rows from `openpyxl`, `COPY` them into a temp table with computed hashes, and insert with `RETURNING` for counts ([INCREMENTAL_ETL.md](INCREMENTAL_ETL.md) §7).

### Q18. How do you deal with Excel quirks?

**Principle.** Normalise types at the boundary: ids as text, numbers as decimals, timestamps parsed explicitly.

**In this project.** `_as_text_id` turns `12346.0` into `12346`, treats `nan`, `none`, and `null` as missing, and keeps stock codes as text because some contain letters. Every sheet in the workbook is read, and a fully blank sheet is skipped.

### Q19. How do you reject the wrong dataset?

**Principle.** Validate the schema contract before parsing rows, and fail with a message that names the problem.

**In this project.** Headers are normalised and matched to the Online Retail II names. An Online Retail I file (with `InvoiceNo` and `UnitPrice`) fails with a message saying so (`test_online_retail_i_columns_are_rejected`).

### Q20. How do you handle Qualtrics' three header rows?

**Principle.** A Qualtrics CSV export has field ids, then question text, then ImportId JSON. Naive readers promote row 2 into column names or treat row 3 as data.

**In this project.** `read_survey` requires the three rows to equal the contract in `customer_satisfaction_survey.json` exactly, then reads data from row 4. The file is UTF-8 with a byte-order mark.

### Q21. What's in a Qualtrics export that you deliberately don't land?

**Principle.** Collect the minimum personal data needed for the analysis.

**In this project.** The contract has IP address, recipient names and email, and latitude and longitude. The generator leaves them blank, and the landing table doesn't have those columns.

### Q22. How did you generate survey data without leaking the future?

**Principle.** A synthetic answer may only depend on information that existed when the respondent answered.

**In this project.** Each response is about the customer's latest sales invoice that can still be completed before the simulation clock. It starts 2–12 days later, and its snapshot includes only invoices with timestamp ≤ the survey start. Returns after the start are ignored even though they're in the file.

### Q23. How do you prove the generator didn't leak?

**Principle.** Make the generation replayable and check it independently.

**In this project.** The validator rebuilds each response's snapshot from raw transactions at the survey start, confirms later invoices are absent, and replays scores, theme, sentiment, and comment from the response seed. A manifest that claims a future invoice was visible fails.

### Q24. Why make synthetic data byte-for-byte deterministic?

**Principle.** Reproducibility lets tests compare files exactly and lets reviewers regenerate the evidence.

**In this project.** The same seed and input reproduce the same bytes. Each response's random stream depends only on the master seed, customer, and invoice, so a later invoice can't change an earlier response. There's no wall-clock "generated at" field. The one test that fails on Linux fails only on line endings (F16).

### Q25. How do you stop synthetic data being mistaken for real?

**Principle.** Mark it in the data, not just in documentation, and make the warehouse enforce it.

**In this project.** Every response has `DataClass = synthetic`, and an accepted-values test on `fact_survey_response.data_class` allows only that. Qualtrics status is `0` (normal response), because status `256` means Qualtrics' own synthetic panel. The fixture has a `FIXTURE.txt` notice not to cite it as Chen (2012).

### Q26. How are time zones handled?

**Principle.** Store source civil times as they are and record their zone, and store operational instants with a zone. Never mix them silently.

**In this project.** Online Retail II timestamps are naive UK times, stored as `timestamp`. Load-log times are `timestamptz`. The `future_date` rule compares naive times to `current_timestamp`, which is fine for 2010 data but needs one zone for live data.

### Q27. How do you handle cancellations and returns?

**Principle.** Keep them as negative facts linked to the business rule that identifies them. Don't delete them, or revenue and churn both go wrong.

**In this project.** Staging flags `is_cancellation` when the invoice starts with `C` or quantity is negative. `line_revenue` goes negative, so the July return nets 90001's revenue to zero after the survey. Churn treats a later cancellation as not a purchase.

### Q28. How are guest checkouts handled?

**Principle.** Keep anonymous transactions for revenue, but don't invent customers for them.

**In this project.** Guest lines (blank Customer ID) load into `fact_sales_line` with a null `customer_key`. The relationship test and the FK rule allow that null. They're never surveyed or scored.

### Q29. How is the Type 2 customer built?

**Principle.** Detect a change in tracked attributes, close the old version, open a new one, and give each version a validity interval.

**In this project.** `stg_customer` gives each customer's current country from their latest invoice. A dbt `check` snapshot on `country` versions it. `dim_customer` converts snapshot times into invoice-time `effective_from` and `effective_to` ([DIMENSIONS.md](DIMENSIONS.md) §2).

### Q30. Why convert snapshot time to business time?

**Principle.** A snapshot records when *the pipeline* noticed a change, not when it happened. Joining facts on pipeline time puts events in the wrong version.

**In this project.** Version 1 starts at the first invoice. Later versions start at `country_observed_at`, the invoice that carried the new country. The open version ends at `9999-12-31`.

### Q31. What breaks when a dimension change arrives late?

**Principle.** If facts store a surrogate key resolved at load time, a later change that moves a version boundary leaves older facts on the wrong version.

**In this project.** Shown by a probe: a 5 October France line for 90003 created version 2 from 5 October, but 90003's 8 October survey kept version 1 (United Kingdom). All 280 checks passed (F1).

### Q32. How would you fix that at scale?

**Principle.** Either re-resolve keys for affected entities or don't store the version key on the fact.

**In this project.** Options: a post-hook that re-keys facts for customers whose versions changed in this run; resolving the version in marts from `customer_id` and event time; or a full refresh of facts when versions change. Add a test that each fact's event time lies inside its version's interval.

### Q33. What about a country change inside one file?

**Principle.** A snapshot of the *current* state can't see intermediate states that occurred between runs.

**In this project.** Customer 90002 bought in the UK in March and in France in May, in the same file, and gets one France version (F14). Building versions from ordered invoice history with `lag(country)` would capture both.

### Q34. How do you test Type 2 integrity?

**Principle.** Test that there's one current row per key, intervals don't overlap, and facts point inside their intervals.

**In this project.** `assert_one_current_customer_version` and `assert_customer_versions_do_not_overlap` exist. The third check, facts inside intervals, doesn't, which is why F1 went unnoticed.

### Q35. What is your data-quality strategy?

**Principle.** Check at every boundary, separate errors from warnings, make results queryable, and make the build fail on errors.

**In this project.** Generator checks → loader checks → 224 generic and 19 singular dbt tests → an 8-rule catalogue with exceptions, results, row counts, and run history ([DATA_QUALITY.md](DATA_QUALITY.md)).

### Q36. How did you decide between ERROR and WARN?

**Principle.** ERROR when the row would make a published number wrong or break integrity. WARN when the row is valid but unusual and someone should look.

**In this project.** Future dates, duplicate responses, invalid NPS or CSAT, broken keys, and count mismatches are ERROR. Classified returns are WARN.

### Q37. Why are returns a warning and not an error?

**Principle.** Don't encode a business process as a defect.

**In this project.** Online Retail II records returns as negative quantities. Treating every negative as an error would fail a clean load. The fixture's three return lines produce the one standing warning.

### Q38. What does row-count reconciliation give you, and what doesn't it?

**Principle.** Counts catch dropped or duplicated rows cheaply. They miss offsetting errors and value-level corruption.

**In this project.** `dq_row_counts` compares landing to fact for sales, responses, and comment themes (14/14, 4/4, 4/4). It caught the extra-row probe that the landing-match test missed (F6). It doesn't cover churn scores (F21).

### Q39. What do dashboards show when a DQ error occurs?

**Principle.** Better stale than wrong, and say which.

**In this project.** `dbt build` skips models downstream of a failing test, so the marts keep the last good data. The NPS 11 probe left `mart_bi_survey` at 4 rows while the fact had 5. The viewer doesn't show a "data as of" timestamp, so users wouldn't know the data is stale.

### Q40. A failing build doesn't record itself. How would you fix it?

**Principle.** Observability must survive the failure it's observing.

**In this project.** `dq_run_history` is downstream of the failing tests, so it's skipped. The probe added no ERROR row (F4). Fix: in `pipeline.dbt_runner.build()`, always run `dbt run --select dq_results dq_run_history` after the build, then raise if the build failed. Or write `results` from an `on-run-end` hook.

### Q41. Bad rows stay in the incremental fact. What's the pattern to avoid that?

**Principle.** Quarantine: validate in staging, route failing rows to a reject table, and let only valid rows reach facts.

**In this project.** The NPS 11 row stayed in `fact_survey_response`, and every later build fails until it's removed (F8). A `stg_*_valid` / `stg_*_rejected` split, with a WARN rule on rejected counts, keeps facts clean.

### Q42. How did you test the data-quality rules themselves?

**Principle.** Tests need tests: inject known-bad data and assert the right rule catches it.

**In this project.** `test_data_quality.py` inserts duplicate, out-of-range, future-dated, and orphan rows into the facts, then checks each rule returns the injected keys and that `dbt test --select tag:dq_error` exits non-zero.

### Q43. Tell me about a test that didn't do what it said.

**Principle.** Check that a test can fail. A test that always passes is a comment.

**In this project.** The two landing-match tests use `A EXCEPT B UNION ALL B EXCEPT A` without parentheses. PostgreSQL evaluates that left to right, so extra fact rows are removed again. A probe confirmed the test missed an extra line (F6). Parentheses fix it.

### Q44. Tell me about a rule that can't fire.

**Principle.** Rules defined on derived flags can become tautologies.

**In this project.** `negative_quantity` fires when quantity < 0 and not a cancellation, but staging defines a cancellation as quantity < 0. Only rows written straight into the fact can trip it (F7).

### Q45. How would you add source freshness?

**Principle.** Alert when a source hasn't delivered within its expected interval.

**In this project.** There's no `freshness` block. I'd declare `ops.load_log` with `loaded_at_field: started_at` and filter by source, or add a model that computes the last `loaded` time per source and a WARN rule after one day.

### Q46. How do you handle schema changes?

**Principle.** Detect changes at the boundary and fail loudly, rather than guessing.

**In this project.** The loader requires exact Qualtrics headers and Online Retail II column names. Facts use `on_schema_change='fail'`. A new survey question would fail the load until the contract JSON is updated.

### Q47. How is reference data managed?

**Principle.** Small, slowly changing reference lists belong in version control, reviewed like code.

**In this project.** Seeds hold touchpoints (5 plus `-1 Unknown`), the survey instrument, the seven themes, and the eight DQ rules. `column_types` pins the DQ rule columns to text.

### Q48. How do you trace a dashboard number back to a file?

**Principle.** Every row should carry lineage back to its load.

**In this project.** Mart row → `response_id` → `fact_survey_response.load_id` → `ops.load_log` (file name, checksum, time). dbt docs show model lineage, and `persist_docs` writes descriptions to PostgreSQL comments.

### Q49. How do you manage configuration and secrets?

**Principle.** Configuration comes from the environment, with safe local defaults. Secrets never go in code or version control.

**In this project.** `CX_DB_*` (or `CX_DATABASE_URL`) for the database, read by both Python and `profiles.yml` through `env_var`. `CX_LLM_API_KEY` for the classifier. The local default password `cx` is acceptable only for the Compose database.

### Q50. Why Docker Compose on port 5435?

**Principle.** A local, disposable, version-pinned database makes the project reproducible on any machine.

**In this project.** `postgres:16` with a health check. Port 5435 avoids clashing with a local 5432. The warehouse tests use a separate `cx_insights_test` database and skip cleanly when PostgreSQL isn't running.

### Q51. How would you orchestrate this in production?

**Principle.** Use an orchestrator for dependencies, retries, schedules, and alerting. Keep tasks idempotent so retries are safe.

**In this project.** Today `python -m pipeline run` loads and builds in one process. In Airflow or Dagster I'd use one task per source load, then `dbt build`, then an always-run task that records `dq_run_history` (F4), then a notification. Classification and churn scoring become upstream tasks that write their CSVs.

### Q52. What cadence and SLAs would you set?

**Principle.** Set cadence by how fast decisions are made, not how fast data arrives.

**In this project.** Surveys and orders are daily business, and churn is a 90-day horizon, so a nightly load and build is enough. The SLA: marts refreshed by 07:00 local time, or the dashboard shows the last good date and the alert says why.

### Q53. What would you monitor?

**Principle.** Monitor volume, freshness, quality, and run outcome, per source.

**In this project.** Rows inserted and skipped per source from `load_log`, time since last `loaded`, `dq_run_history.alert_level`, WARN counts trend, `theme_review_queue` size, and churn score distribution per model.

### Q54. How do you observe the ML parts of the pipeline?

**Principle.** Store model identity and inputs with every output so you can explain and compare.

**In this project.** Every classification row stores both prompts' themes and confidences and `model_name`. Every churn row stores all eight features and `model_name`. There's no model version or prompt hash yet. I'd add both.

### Q55. How do you backfill?

**Principle.** Backfills should reuse the normal path with a wider input, not a special script.

**In this project.** Load historical files through the same loader. Facts pick them up by `load_id`. If dimension versions changed, follow with `--full-refresh` on the facts so keys are re-resolved (F1).

### Q56. Full refresh or incremental?

**Principle.** Incremental saves time at the cost of correctness risk when upstream logic or dimensions change. Full refresh is always correct but costs more.

**In this project.** Facts are incremental, and dimensions and marts are full tables. At fixture scale a full refresh takes seconds. At Online Retail II scale it would still be minutes, so I'd schedule a weekly full refresh until F1 is fixed properly.

### Q57. How are source deletes handled?

**Principle.** Decide explicitly: ignore, soft-delete, or hard-delete, and make the snapshot agree.

**In this project.** Landing never deletes. The snapshot sets `invalidate_hard_deletes=false`, so a customer missing from a later state keeps an open version. That fits append-only files. A CDC source would need delete handling.

### Q58. How would you honour a right-to-erasure request?

**Principle.** Know every place a person's data lives, including history, and have a tested erase path.

**In this project.** A customer id appears in landing, the snapshot, dimensions, facts, marts, and the classification and churn files. Erasure means deleting or pseudonymising in landing and the snapshot, then a full refresh. Comment text needs the same treatment. This isn't built.

### Q59. How do you handle personal data in free-text comments?

**Principle.** Assume free text contains personal data. Redact before it leaves your boundary, and restrict who can read it.

**In this project.** Comments land as text and appear in the review queue. There's no redaction. Before sending real comments to a hosted LLM I'd add redaction or use a local model through the OpenAI-compatible endpoint.

### Q60. Why did one test fail on Linux?

**Principle.** Byte-level reproducibility tests break across operating systems unless line endings are pinned.

**In this project.** `test_checked_in_sample_matches_the_generator` compares the checked-in `about.json` (CRLF) with a fresh LF file. It passes after normalising line endings. A `.gitattributes` with `eol=lf` for data files fixes it for everyone (F16).

### Q61. What CI would you set up?

**Principle.** Every pull request should run fast checks, and merges should run the full build against a disposable database.

**In this project.** GitHub Actions with a `postgres:16` service: `pip install -r requirements.txt`, `python -m unittest discover -s tests`, then `dbt build`. Add slim CI later with `state:modified+` and `--defer`.

### Q62. How do you test code that needs a database?

**Principle.** Use a real database of the same engine, isolated per test run.

**In this project.** The warehouse tests create and reset `cx_insights_test`, and skip with a clear message when PostgreSQL isn't running. All 46 tests ran against PostgreSQL 16 for this documentation.

### Q63. How are unit and integration tests split?

**Principle.** Unit tests for pure logic, integration tests for contracts between components.

**In this project.** Unit: the generator (16), themes (15), churn (7), and BI metrics (3). Integration: the warehouse (4) and data quality (1), which load files and run dbt.

### Q64. Why stub the LLM in tests?

**Principle.** Tests must be deterministic, free, and offline. Test your logic, not the vendor.

**In this project.** A fake transport returns canned JSON per prompt. Tests check temperature 0 and the strict schema on the request, both prompts used, and each review route. No live call is tested, which is why no live accuracy is claimed.

### Q65. How do ML outputs reach the warehouse?

**Principle.** Treat model outputs as another source with a contract.

**In this project.** Classifiers and churn models write CSVs with fixed columns. The loader validates enums, model names, and probability ranges, and lands them with `load_id`. dbt joins them into facts.

### Q66. Why files between ML and the warehouse, not direct writes?

**Principle.** Files decouple runtimes, give an audit artefact, and reuse the same idempotent loader.

**In this project.** The same checksum and key logic protect scores and classifications. The cost is that corrections need a versioned key (F2).

### Q67. Where should churn features be computed?

**Principle.** In one place, ideally the warehouse, so training, scoring, and dashboards share definitions.

**In this project.** Features are computed in Python from files (F13), while the dashboard shows warehouse facts. Both treat cancellations the same today, but they're separate code paths. I'd compute features in a dbt model over `fact_sales_line` and `fact_survey_response`.

### Q68. What's training-serving skew, and where could it appear here?

**Principle.** Skew is a difference between features at training time and at scoring time.

**In this project.** Training uses the synthetic panel, where sentiment comes from NPS. Fixture scoring uses manifest sentiment, which is also NPS-based, so they agree. Real data would have classified themes, which `negative_theme_count` doesn't use, so the definition would need settling first.

### Q69. How do you keep the LLM step reliable operationally?

**Principle.** Timeouts, retries with backoff, rate limiting, idempotent outputs, and cost tracking.

**In this project.** The client has a 60-second timeout and no retries. A failure stops the run. I'd add retries for 429 and 5xx responses, per-comment caching keyed on comment hash and prompt version, and a concurrency limit.

### Q70. Local model through Ollama or a hosted API?

**Principle.** Weigh data residency, cost, latency, quality, and operational burden.

**In this project.** The client works with any OpenAI-compatible endpoint, and Ollama serves one locally. Pointing `CX_LLM_BASE_URL` at it would keep comments on the machine. That hasn't been run, and the decision should come from a gold-set comparison of both.

### Q71. How do you store model outputs for audit?

**Principle.** Store enough to reproduce or challenge each decision.

**In this project.** Per comment: both prompts' themes and confidences, the published confidence, review status and reason, and model name. Rationales aren't stored. I'd keep them for reviewer context, rendered as plain text.

### Q72. How would the human review loop work end to end?

**Principle.** Reviewer decisions are data. Version them and let the latest win.

**In this project.** `theme_review_queue` lists pending rows. The fix for F2 adds `review_version` to the classification key, keeps history in landing, picks the latest in staging, and lets the fact's `delete+insert` replace the row.

### Q73. What's the cross-source ordering risk?

**Principle.** When one fact depends on another source via an inner join, arrival order matters for incremental logic.

**In this project.** `fact_comment_theme` inner-joins `fact_survey_response`. A classification whose survey hasn't arrived is dropped. If a later classification file is processed first, the earlier rows fall below the high-water mark for good (F20). Reconciliation would fail the build, and recovery is a full refresh.

### Q74. How would you move this to Snowflake?

**Principle.** Change the profile and the engine-specific SQL, and use the platform's strengths.

**In this project.** `dbt-snowflake`, `merge` for facts, `qualify` instead of `distinct on`, `generator()` for the date spine, `COPY INTO` from a stage instead of Python inserts, and clustering on `date_key` for large facts.

### Q75. And BigQuery?

**Principle.** Partition and cluster to control scan cost, and avoid row-by-row inserts.

**In this project.** Load jobs from GCS, facts partitioned by date and clustered by customer, `merge` or `insert_overwrite` incremental, `generate_date_array` for the spine. Hash keys as `STRING`.

### Q76. And Databricks?

**Principle.** Delta tables with `MERGE`, Auto Loader for files, and expectations for quality.

**In this project.** Auto Loader into bronze (landing), dbt-databricks for silver and gold, Delta `MERGE` for facts, and either keep the `dq` schema or map rules to DLT expectations.

### Q77. How would you partition facts at scale?

**Principle.** Partition on the most common filter, usually a date, and cluster on high-cardinality join keys.

**In this project.** `fact_sales_line` by invoice month, clustered on `customer_key`. `fact_survey_response` is small and wouldn't need it. PostgreSQL would use native range partitioning by `invoice_date`.

### Q78. What indexes exist, and what would you add?

**Principle.** Index for the queries you run: incremental filters, joins, and lookups.

**In this project.** Landing has indexes on `load_id`, `customer_id`, and `invoice_date`, and primary keys on the business keys. dbt-built tables have none. I'd add indexes on fact `customer_key` and `date_key`, and on `dim_customer (customer_id, effective_from)` for the interval join.

### Q79. When should raw and staging views become tables?

**Principle.** Materialise when a view is read many times per build or is expensive to compute.

**In this project.** `stg_transaction_line` feeds `stg_customer`, `dim_product`, `dim_date`, and the fact, so it's computed four times per build. At fixture scale that's free. At a million rows I'd make it a table.

### Q80. How would you control cloud cost?

**Principle.** Incremental processing, partition pruning, right-sized compute, and extracts for BI.

**In this project.** Incremental facts already avoid rescans. I'd add partition filters, auto-suspend on the warehouse, and Tableau extracts so dashboards don't query live.

### Q81. What's a data contract, and where are they here?

**Principle.** An agreed schema and semantics between a producer and a consumer, enforced automatically.

**In this project.** `customer_satisfaction_survey.json` defines the survey's columns, header rows, scales, and choices, and the loader enforces it. The classification and churn CSVs have implicit contracts enforced by enums and ranges.

### Q82. How do you keep one metric consistent across tools?

**Principle.** Define a metric once, in the warehouse or a semantic layer, and have tools read it.

**In this project.** The browser computes true NPS. The Tableau workbook's `Mean NPS` is an average (F3). I'd define NPS in a dbt mart or the dbt Semantic Layer, and make Tableau use promoter and detractor counts.

### Q83. What goes in marts, and what in BI calculations?

**Principle.** Row-level, reusable logic goes in marts. Aggregation that depends on the user's slice goes in BI.

**In this project.** Segment bands, theme fallback to `unknown`, and churn context are in marts. NPS must be computed at the slice, so it belongs in BI as a ratio of counts.

### Q84. How do you handle small samples on a dashboard?

**Principle.** Show n, suppress below a threshold, or show intervals.

**In this project.** The fixture's "delivery → NPS −100" is one response (F15). I'd hide NPS below 30 responses and print n on every tile.

### Q85. How is the warehouse documented?

**Principle.** Documentation should live with the code and be generated.

**In this project.** Model and column descriptions in schema YAML, `persist_docs` writing them as PostgreSQL comments, and `python -m pipeline docs` generating the dbt docs site.

### Q86. How would you onboard a new source, say support tickets?

**Principle.** Contract, landing, raw, staging, conformed dimensions, a new fact, tests, and a mart.

**In this project.** A ticket CSV contract, a `landing.support_ticket` table keyed by ticket id, `stg_support_ticket`, a `fact_support_ticket` keyed to `dim_customer` and `dim_date`, and a DQ reconciliation row. The bus matrix gains a row.

### Q87. How would you add a second survey?

**Principle.** Add a survey identifier at the source and stop hard-coding the instrument.

**In this project.** `fact_survey_response` joins `dim_survey` by the literal name "Customer Satisfaction Survey". I'd add `survey_id` to the export contract and the seed, and join on it.

### Q88. When would streaming be worth it?

**Principle.** When decisions need minutes, not days, and the source can emit events.

**In this project.** Not for NPS reporting or 90-day churn. A real-time "angry customer" alert from a detractor response could justify an event path for that one signal.

### Q89. How would you take CDC from an operational database instead of files?

**Principle.** Log-based CDC (for example Debezium) gives inserts, updates, and deletes with ordering.

**In this project.** Replace file loads with a CDC topic into landing tables that keep operation type and log position. Use log position as the incremental high-water mark, and handle deletes in the snapshot.

### Q90. How do you read a workbook with two sheets?

**Principle.** Read every sheet with the same header contract, and keep the sheet name for lineage.

**In this project.** `_load_xlsx` iterates every sheet (`Year 2009-2010`, `Year 2010-2011`), skips blank sheets, and maps headers per sheet. The sheet name isn't kept on the line. I'd add it.

### Q91. How do you avoid floating-point problems with prices?

**Principle.** Parse money as decimal. Never round-trip through binary floats.

**In this project.** The parser reads `Price` as a Python float, then formats it to 6 decimal places for the hash and a `Decimal`. That's safe for 2-decimal prices, but parsing straight to `Decimal` would be cleaner.

### Q92. What real Online Retail II quirks would you plan for?

**Principle.** Profile the real file before trusting the fixture.

**In this project.** The source notes describe zero prices, a few negative prices, missing descriptions, and guest lines. Analyses of the real file also commonly report non-product codes such as postage and manual adjustments. I'd add a `product_type` dimension attribute, a WARN rule for zero and negative prices, and revenue excluding fees.

### Q93. How do you keep a portfolio demo honest?

**Principle.** Label evidence by how it was obtained, and state what wasn't done.

**In this project.** Every document carries Run, Tested, Synthetic, Not run, or Not built. Live theme accuracy and Tableau screenshots aren't claimed.

### Q94. What's the biggest technical risk?

**Principle.** The one that produces wrong numbers silently.

**In this project.** F1. A late-arriving dimension change leaves facts on the wrong customer version, and every test still passes.

### Q95. How would you prioritise the 28 findings?

**Principle.** Silent wrong numbers first, then lost data, then loud failures, then hygiene.

**In this project.** F1 (silent) and F3 (wrong KPI), then F2 and F5 (lost or blocked data), then F4 and F8 (failure handling), then the medium and low items.

### Q96. What would you do differently?

**Principle.** Be specific.

**In this project.** Add an event-time-in-interval test the day Type 2 went in. Version the classification key from the start. Build the Tableau workbook in Tableau, not as hand-written XML.

### Q97. How did you choose the fixture's rows?

**Principle.** A small fixture should exercise every rule.

**In this project.** 14 lines cover a zero-quantity adjustment, a return without a `C` prefix, a `C` cancellation, a guest line, a country change (UK to France), a repeat buyer, and a customer at the clock who can't be surveyed.

### Q98. How do you know the fixture numbers are right?

**Principle.** Compute expected values by hand and assert them.

**In this project.** NPS −25 (one detractor of four), CSAT 3.75, and 90001's monetary value 133.80 (12 × 6.95 + 24 × 2.10) are all asserted in tests.

### Q99. Explain the project to a non-technical stakeholder.

**Principle.** Outcome, not plumbing.

**In this project.** "It puts what customers say and what they buy in one place, on one timeline. You can see which part of the experience is weakest, what people complain about, and who is unlikely to buy again, and the numbers check themselves every night."

### Q100. What does "done" mean for this project?

**Principle.** Done means reproducible, tested, documented, and honest about its limits.

**In this project.** Reproducible: a fresh run matches the recorded results exactly. Tested: 280 dbt nodes and 46 Python tests. Documented: this set. Honest: synthetic data, an unopened workbook, no live LLM score, and 28 open findings.

---

## B. SQL (Q101–Q150)

### Q101. Write NPS in SQL.

**Principle.** NPS is a ratio of counts, computed at the grain of the question.

**In this project.**

```sql
select 100.0 * (count(*) filter (where nps >= 9)
              - count(*) filter (where nps <= 6)) / nullif(count(*), 0) as nps
from marts.mart_bi_survey;      -- −25 on the fixture
```

### Q102. `FILTER (WHERE …)` or `CASE` inside an aggregate?

**Principle.** They're equivalent. `FILTER` is clearer and standard SQL, but not every engine supports it, so `sum(case when … then 1 else 0 end)` is the portable form.

**In this project.** `theme_summary` and `dq_run_history` use `count(*) filter (where …)`. On BigQuery I'd use `countif`. On Snowflake, `count_if`.

### Q103. Why can't you average NPS across groups?

**Principle.** NPS is non-additive. The average of group NPS values ignores group sizes and the promoter–detractor structure.

**In this project.** UK NPS 0 (2 responses) and France −100 (1 response) average to −50, but the true combined NPS over those 3 responses is −33.3. Always recompute from counts.

### Q104. What does `DISTINCT ON` do, and what's the portable alternative?

**Principle.** PostgreSQL's `DISTINCT ON (keys) … ORDER BY keys, x` keeps the first row per key. Elsewhere, use `row_number()` with `QUALIFY` or a subquery.

**In this project.** `mart_bi_churn` picks the latest survey at or before each score with `distinct on (customer_id, score_date, model_name) … order by …, start_date desc`.

### Q105. How do you pick the latest row per customer?

**Principle.** A window function ranks rows within a partition, and you filter on rank 1.

**In this project.**

```sql
row_number() over (partition by customer_id order by invoice_date desc, invoice desc) as recency
… where recency = 1
```

`stg_customer` uses this to get the current country.

### Q106. Why add a second column to the window ordering?

**Principle.** Without a unique ordering, ties are broken arbitrarily, and results can change between runs.

**In this project.** `stg_customer` breaks ties on `invoice`, and `dim_product` on `line_hash`. `mart_bi_churn` orders only by `start_date`, so two surveys at the same instant would be picked arbitrarily (F28). Add `response_id` as a tie-break.

### Q107. How do you join a fact to a Type 2 dimension?

**Principle.** Join on the natural key and a half-open interval containing the event time.

**In this project.**

```sql
on c.customer_id = f.customer_id
and f.start_date >= c.effective_from
and f.start_date <  c.effective_to
```

The half-open interval guarantees at most one match.

### Q108. What's the difference between `IS DISTINCT FROM` and `<>`?

**Principle.** `<>` returns NULL when either side is NULL, so the row is filtered out. `IS DISTINCT FROM` treats NULLs as comparable values.

**In this project.** `assert_customer_segment` and `assert_comment_theme_matches_seed` use `is distinct from`, so a missing segment or seed counts as a failure instead of slipping through.

### Q109. What's wrong with `A EXCEPT B UNION ALL B EXCEPT A`?

**Principle.** In PostgreSQL, `UNION` and `EXCEPT` have the same precedence and associate left to right. `INTERSECT` binds tighter.

**In this project.** The query becomes `((A − B) ∪ B) − A`, which removes extras. A probe confirmed the landing-match test missed an extra fact row (F6). Fix:

```sql
(select k from fact except select k from stg)
union all
(select k from stg except select k from fact)
```

### Q110. `EXCEPT`, `NOT EXISTS`, or `LEFT JOIN … IS NULL`?

**Principle.** All find anti-joins. `EXCEPT` compares whole rows and removes duplicates. `NOT EXISTS` is NULL-safe and usually the clearest. `LEFT JOIN … IS NULL` lets you return columns from the left side.

**In this project.** `dq_exceptions` uses `left join … where dim.key is null` for broken foreign keys, so it can report the missing key value in `detail`.

### Q111. How do you find duplicate keys?

**Principle.** `GROUP BY key HAVING count(*) > 1`.

**In this project.** `duplicate_response` in `dq_exceptions` and `assert_churn_score_grain` both use it, and report the count in the detail.

### Q112. How do you detect overlapping intervals?

**Principle.** Two intervals overlap when each starts before the other ends.

**In this project.**

```sql
from dim_customer a join dim_customer b
  on a.customer_id = b.customer_id and a.customer_key <> b.customer_key
 and a.effective_from < b.effective_to
 and b.effective_from < a.effective_to
```

That's `assert_customer_versions_do_not_overlap`.

### Q113. How do you build a date spine?

**Principle.** Generate one row per day between bounds, then derive attributes.

**In this project.** `generate_series(start_date, end_date, interval '1 day')::date`, bounded by the wider of the observed dates and 2009–2012. It yields 1,461 rows.

### Q114. How do you build a `YYYYMMDD` integer key?

**Principle.** Format, then cast. Or use arithmetic for speed.

**In this project.** `to_char(full_date, 'YYYYMMDD')::integer`. The arithmetic form is `extract(year)*10000 + extract(month)*100 + extract(day)`.

### Q115. How do you compute `effective_to` from the next version?

**Principle.** `lead()` over the ordered versions, with a sentinel for the last.

**In this project.** `coalesce(lead(country_observed_at) over (partition by customer_id order by dbt_valid_from, customer_key), timestamp '9999-12-31')`.

### Q116. `ON CONFLICT DO NOTHING` or `DO UPDATE`?

**Principle.** `DO NOTHING` keeps the first write. `DO UPDATE SET … = excluded.…` makes the last write win, and a `WHERE` can restrict which updates apply.

**In this project.** The loader uses `DO NOTHING` everywhere. For classifications, `DO UPDATE … WHERE excluded.review_version > target.review_version` would let reviewer decisions win (F2).

### Q117. What's a partial unique index, and why use one here?

**Principle.** A unique index with a `WHERE` clause enforces uniqueness only on a subset of rows.

**In this project.** `unique (source_name, file_checksum) where status = 'loaded'` allows many `skipped_duplicate` rows for the same file but only one `loaded` row, which makes concurrent duplicate loads impossible.

### Q118. How do you clean blanks and nulls?

**Principle.** Normalise empty strings to NULL (`nullif`), then supply defaults (`coalesce`) where the business wants them.

**In this project.** `coalesce(nullif(stock_code,''), 'UNKNOWN')`, `coalesce(nullif(trim(description),''), 'Unknown')`, and `nullif(customer_id,'')`.

### Q119. `numeric` or `float` for money?

**Principle.** `numeric` is exact decimal. Floats accumulate binary rounding errors.

**In this project.** Price is `numeric(18,6)`, line revenue is `(quantity * price)::numeric(18,6)`, and `assert_line_revenue` checks the equality exactly.

### Q120. `timestamp` or `timestamptz`?

**Principle.** `timestamptz` stores an instant and converts on display. `timestamp` stores a wall-clock reading with no zone.

**In this project.** Source events are `timestamp` (naive UK times). Load-log times are `timestamptz`. Compare like with like.

### Q121. `count(*)` or `count(column)` after a left join?

**Principle.** `count(*)` counts the NULL-extended rows from an unmatched left join. `count(column)` doesn't.

**In this project.** `theme_summary` uses `count(facts.response_id)`, so themes with no comments show 0, not 1.

### Q122. How do you count two statuses in one pass?

**Principle.** Conditional aggregation.

**In this project.**

```sql
count(facts.response_id) filter (where facts.review_status = 'accepted')       as accepted_count,
count(facts.response_id) filter (where facts.review_status = 'pending_review') as pending_review_count
```

### Q123. Share of total per touchpoint?

**Principle.** A window aggregate over the whole result.

**In this project.**

```sql
select touchpoint, count(*) as n,
       round(100.0 * count(*) / sum(count(*)) over (), 1) as pct
from marts.mart_bi_survey group by touchpoint;   -- Post-purchase email 75%, Delivery 25%
```

### Q124. Running net revenue by day?

**Principle.** A cumulative window with an explicit frame.

**In this project.**

```sql
select full_date, revenue,
       sum(revenue) over (order by full_date rows between unbounded preceding and current row) as running
from marts.mart_sales_daily;      -- ends at 112.10
```

### Q125. `date_trunc` or `to_char` for months?

**Principle.** `date_trunc('month', ts)` keeps a date type, which sorts and filters correctly in BI tools. `to_char` gives a label.

**In this project.** The marts expose `survey_month` and `score_month` as `'YYYY-MM'` text. That's fine for the browser, but Tableau would treat it as a string, not a date. I'd add a `date_trunc` column (Q222).

### Q126. Top N per group?

**Principle.** `row_number()` per partition, then filter.

**In this project.** "Highest-risk customer per country and model": `row_number() over (partition by country, model_name order by churn_probability desc) = 1` on `mart_bi_churn`.

### Q127. How do you compute a median?

**Principle.** `percentile_cont(0.5) within group (order by x)` in PostgreSQL. Engines vary.

**In this project.** The training medians (NPS 8, CSAT 4, recency 45) are computed in numpy. A SQL feature model would use `percentile_cont`.

### Q128. Write a reconciliation query.

**Principle.** Compare counts (and ideally sums) between layers in one result.

**In this project.** `dq_row_counts` unions three scalar-subquery pairs (landing vs fact) and computes a difference and a status. Adding `sum(line_revenue)` vs the landing `sum(quantity*price)` would catch value drift too.

### Q129. Write the test that would have caught F1.

**Principle.** Assert that every fact's event time falls in its dimension version.

**In this project.**

```sql
select f.response_id
from {{ ref('fact_survey_response') }} f
join {{ ref('dim_customer') }} d on d.customer_key = f.customer_key
where f.start_date < d.effective_from or f.start_date >= d.effective_to
```

On the late-arriving probe, this returns 90003's 8 October response.

### Q130. Latest survey before each score, without `DISTINCT ON`?

**Principle.** A lateral subquery with `ORDER BY … LIMIT 1` per outer row.

**In this project.**

```sql
from fact_churn_score s
left join lateral (
  select r.touchpoint_key, r.response_id from fact_survey_response r
  where r.customer_id = s.customer_id and r.start_date <= s.score_date
  order by r.start_date desc, r.response_id desc limit 1) r on true
```

### Q131. When is `LATERAL` better than `DISTINCT ON`?

**Principle.** `LATERAL` can use an index per outer row and stops early. `DISTINCT ON` sorts the whole joined set.

**In this project.** With an index on `(customer_id, start_date)`, the lateral form scales better as survey history grows.

### Q132. How do you investigate a slow query?

**Principle.** `EXPLAIN (ANALYZE, BUFFERS)`: compare estimated and actual rows, look for sequential scans on big tables, and check sort and hash spills.

**In this project.** The interval join in facts and the `count(*)` in the loader are the first places I'd look at full scale.

### Q133. What index supports the Type 2 interval join?

**Principle.** A B-tree on (natural key, start) lets the planner seek to the customer and range-scan.

**In this project.** `create index on core.dim_customer (customer_id, effective_from)`. For many versions per key, a GiST index on `tsrange(effective_from, effective_to)` is another option.

### Q134. Are CTEs optimisation fences in PostgreSQL?

**Principle.** Before PostgreSQL 12 they always were. Since 12, a CTE referenced once and without side effects is inlined, and `MATERIALIZED` forces the old behaviour.

**In this project.** On PostgreSQL 16, the models' single-use CTEs inline.

### Q135. `UNION` or `UNION ALL`?

**Principle.** `UNION` removes duplicates, which costs a sort or hash. Use `UNION ALL` unless you need deduplication.

**In this project.** `dq_exceptions` stacks rule outputs with `union all`. Each rule's rows are already distinct, and duplicates would be informative anyway.

### Q136. When would you use a recursive CTE?

**Principle.** Hierarchies and graphs: org charts, bills of materials, category trees.

**In this project.** Not needed. A product category hierarchy from real stock codes would be the first use.

### Q137. How would you unpivot the five driver ratings?

**Principle.** A lateral `VALUES` list turns columns into rows.

**In this project.**

```sql
select r.response_id, d.driver, d.rating
from marts.mart_bi_survey r
cross join lateral (values ('delivery', r.delivery_rating), ('quality', r.product_quality),
  ('value', r.value_for_money), ('support', r.support_quality), ('website', r.website_experience)) d(driver, rating);
```

That gives Tableau one field to put on an axis.

### Q138. Why bind parameters instead of formatting strings?

**Principle.** Bound parameters prevent SQL injection and let the server reuse plans.

**In this project.** The viewer's filter values go in as `:country`, `:theme`, and so on through SQLAlchemy `text()`. Column names come from a fixed dictionary, never from the request.

### Q139. Can identifiers be parameterised?

**Principle.** No. Placeholders are for values only. Identifiers must come from a whitelist or be quoted with a safe function.

**In this project.** `_rows()` maps request keys to known column names, so `?drop=1` is simply ignored.

### Q140. How do you avoid division by zero?

**Principle.** `nullif(denominator, 0)` yields NULL instead of an error.

**In this project.** The NPS SQL above uses `nullif(count(*), 0)`. In Python, `bi.metrics.nps()` returns `None` for no rows, so the viewer shows "—".

### Q141. How does rounding differ between Python and SQL?

**Principle.** Python's `round()` uses round-half-to-even. PostgreSQL `round(numeric)` rounds half away from zero.

**In this project.** The generator implements explicit half-up rounding for NPS and ratings, so scores don't depend on Python's banker's rounding.

### Q142. Count distinct purchase invoices per customer.

**Principle.** `count(distinct …)` with a filter for the definition of a purchase.

**In this project.**

```sql
select customer_id, count(distinct invoice) filter (where quantity > 0 and not is_cancellation) as frequency
from core.fact_sales_line where invoice_date <= :as_of group by 1;
```

### Q143. Compute recency as of a date in SQL.

**Principle.** Difference between the cutoff date and the last qualifying event date.

**In this project.** `(:as_of::date - max(invoice_date::date) filter (where quantity > 0 and not is_cancellation))` gives 0 for 90001 and 12 for 90002 at 2010-06-01.

### Q144. How would you rebuild all churn features in SQL?

**Principle.** One model per feature family, joined on customer and cutoff. Every predicate uses `<= cutoff`.

**In this project.** A `features_churn` dbt model parameterised by a `cutoffs` seed: purchases (recency, frequency, monetary, cancellation rate) from `fact_sales_line`, and the latest survey from `fact_survey_response` via `LATERAL`. That removes the Python/warehouse split (F13).

### Q145. What's a gaps-and-islands problem, and where could it apply?

**Principle.** Grouping consecutive rows into runs, usually with `row_number()` differences or a `lag`-based "new group" flag and a running sum.

**In this project.** Purchase streaks or monthly activity runs per customer would be islands. They're a good churn feature candidate.

### Q146. `DELETE + INSERT` or `MERGE`?

**Principle.** `MERGE` does the upsert in one statement with matched and not-matched branches. `delete+insert` is two statements in one transaction, simpler and portable.

**In this project.** dbt's `delete+insert` deletes fact rows whose key is in the new batch, then inserts the batch. The result is the same as an upsert for these facts.

### Q147. What transaction isolation does the loader rely on?

**Principle.** PostgreSQL defaults to READ COMMITTED. Each statement sees data committed before it began.

**In this project.** Uniqueness is enforced by indexes, so it's safe. The `count(*)` before and after can include another session's rows (F18).

### Q148. How do descriptions reach the database?

**Principle.** `COMMENT ON TABLE` and `COMMENT ON COLUMN` make documentation visible to any SQL client.

**In this project.** `persist_docs: {relation: true, columns: true}` makes dbt issue `comment on` statements for every documented model and column.

### Q149. How would you store Qualtrics metadata like ImportIds?

**Principle.** Semi-structured metadata fits `jsonb` with GIN indexes when it must be queryable.

**In this project.** The header rows are validated, not stored. If survey versions changed over time, I'd store the three header rows per load in a `jsonb` column on `load_log`.

### Q150. How do you test SQL logic?

**Principle.** Write queries that return the rows that violate the rule. Zero rows means pass.

**In this project.** All 19 singular dbt tests follow that pattern, and each DQ rule returns one row per offending entity with a readable `detail`.

---

## C. dbt (Q151–Q200)

### Q151. How is the dbt project organised?

**Principle.** Folders by layer, with configuration set per folder in `dbt_project.yml`, so models inherit schema and materialisation.

**In this project.** `models/raw`, `staging`, `core`, `marts`, `dq`, plus `seeds`, `snapshots`, `tests`, and `macros`. Raw and staging are views, core and marts are tables, and DQ is views, with facts and run history overridden to incremental in their config blocks.

### Q152. What's the difference between `source()` and `ref()`?

**Principle.** `source()` points at tables dbt doesn't build, and enables freshness and lineage. `ref()` points at dbt nodes and builds the DAG.

**In this project.** Six sources (five landing tables and `ops.load_log`) are declared in `sources.yml`. Every model above raw uses `ref()`.

### Q153. Which materialisations are used, and why?

**Principle.** Views for cheap, always-fresh transforms. Tables for expensive or heavily read models. Incremental for large append-mostly facts. Ephemeral for reusable CTEs.

**In this project.** 12 views (raw and staging), 6 dimension tables, 4 incremental facts, 6 mart tables, 3 DQ views, and 1 append-only incremental (run history). 32 models in total.

### Q154. How does an incremental model work?

**Principle.** On the first run (or with `--full-refresh`), dbt builds the whole table. Afterwards, `is_incremental()` is true and the model selects only new rows, which dbt merges in using the configured strategy.

**In this project.**

```sql
{% if is_incremental() %}
where load_id > (select coalesce(max(load_id), 0) from {{ this }})
{% endif %}
```

### Q155. What does `unique_key` with `delete+insert` do?

**Principle.** dbt deletes target rows whose key is in the new batch, then inserts the batch, so re-processed keys replace old rows instead of duplicating them.

**In this project.** `line_hash`, `response_id`, and the churn triple. That's why a reprocessed file couldn't duplicate fact rows, even without the loader's checksum.

### Q156. What are the `on_schema_change` options?

**Principle.** `ignore` (the default), `fail`, `append_new_columns`, and `sync_all_columns`.

**In this project.** Facts use `fail`, so a column change needs a deliberate `--full-refresh`. `dq_run_history` uses `append_new_columns`, so its history survives new columns.

### Q157. Why filter on `load_id` instead of an event timestamp?

**Principle.** Event-time filters miss late data. Arrival sequences don't.

**In this project.** A 2009 invoice in a file loaded today has a new `load_id` and is picked up. The trade-off is that `load_id` is shared across sources, which creates the ordering edge case in F20.

### Q158. When do you run `--full-refresh`?

**Principle.** After logic changes that affect existing rows, schema changes, or dimension corrections that facts depend on.

**In this project.** After a late dimension change (F1), after deleting a bad file's landing rows, or after changing `stg_*` logic. Snapshots aren't affected by `--full-refresh`.

### Q159. What snapshot strategies are there?

**Principle.** `timestamp` uses an `updated_at` column. `check` compares a list of columns (or all of them) with the open row.

**In this project.** `check` on `country`, because the source has no `updated_at` for a customer. Customers are derived from transactions.

### Q160. Why snapshot only `country`?

**Principle.** Track history only for attributes that matter to analysis. Every tracked column multiplies versions.

**In this project.** Country is the only customer attribute in the source, and the one the dashboards filter on.

### Q161. What are `dbt_scd_id`, `dbt_valid_from`, and `dbt_valid_to`?

**Principle.** dbt's snapshot metadata: a unique hash per version, and the interval when the version was current in snapshot time.

**In this project.** `dbt_scd_id` becomes `customer_key`. The validity columns are kept as `snapshot_valid_*` for audit, and replaced by invoice-time `effective_*` for joins.

### Q162. How are hard deletes handled in snapshots?

**Principle.** By default, a key that disappears keeps its open row. Older projects set `invalidate_hard_deletes=true` to close it. Newer dbt versions replace that with a `hard_deletes` setting (`ignore`, `invalidate`, or `new_record`).

**In this project.** `invalidate_hard_deletes=false`. Customers derived from transactions never disappear from an append-only landing table.

### Q163. Why isn't snapshot time good enough for business history?

**Principle.** It records when the pipeline ran, which might be days after the change.

**In this project.** All versions from the first build share one `dbt_valid_from`. `dim_customer` uses invoice times so facts land in the right version.

### Q164. When are seeds appropriate?

**Principle.** Small, static, version-controlled lookups. Not data that changes daily or is large.

**In this project.** Four seeds: touchpoints, the survey instrument, themes, and DQ rules. `column_types` pins `dq_rule` columns to text, and the seed goes to the `dq` schema.

### Q165. What does the custom `generate_schema_name` macro do?

**Principle.** By default dbt names a custom schema `<target_schema>_<custom>`. Overriding the macro changes that.

**In this project.** It returns the custom name as is (`raw`, `core`, `marts`), so every environment uses the same schema names. In a shared database you'd keep a target prefix for dev to avoid collisions.

### Q166. What does `persist_docs` do?

**Principle.** It writes model and column descriptions into the database as comments.

**In this project.** Enabled for relations and columns. An analyst in `psql` or a BI tool sees the same descriptions as dbt docs.

### Q167. Which generic tests are used?

**Principle.** dbt ships `unique`, `not_null`, `accepted_values`, and `relationships`. Packages add more.

**In this project.** 143 `not_null`, 39 `unique`, 30 `accepted_values`, and 12 `relationships`. 224 in total.

### Q168. How do singular tests work?

**Principle.** A `.sql` file in `tests/` that selects failing rows. Zero rows passes.

**In this project.** 19 singular tests. Seven read one rule each from `dq_exceptions`. Others check grain, ranges, Type 2 integrity, segments, and the churn score-date rule.

### Q169. How do you configure severity?

**Principle.** `severity: warn|error`, plus `warn_if` and `error_if` thresholds such as `>10`. Tags group tests for selection.

**In this project.** The return rule is `severity='warn'` and tagged `dq_warn`. Seven rule tests are `severity='error'` and tagged `dq_error`, so `dbt test --select tag:dq_error` runs just the gate.

### Q170. What's the difference between `dbt build` and `dbt run` plus `dbt test`?

**Principle.** `build` runs seeds, snapshots, models, and tests in DAG order, and tests each node before building its children. A failing test skips downstream nodes.

**In this project.** `python -m pipeline run` calls `dbt build`. The 280 nodes run as one DAG.

### Q171. Why does downstream skipping matter here?

**Principle.** It stops bad data propagating, but also stops anything downstream that you wanted to run regardless.

**In this project.** Good: the NPS 11 probe left marts untouched. Bad: `dq_run_history` was skipped too, so the failure wasn't recorded (F4).

### Q172. Give examples of node selection.

**Principle.** `model+` (model and descendants), `+model` (ancestors), `@model` (descendants and their ancestors), `tag:x`, `path:models/core`, `state:modified+`, and `--exclude`.

**In this project.** `dbt test --select tag:dq_error`, `dbt run --select dq_run_history`, `dbt build --full-refresh -s fact_sales_line+`.

### Q173. What's `invocation_id` for?

**Principle.** A unique id for each dbt command, available in Jinja and in the artefacts.

**In this project.** `dq_run_history` uses it as `dq_run_id`, and the incremental filter skips an id already recorded, so re-running the model in one invocation doesn't append twice.

### Q174. How would you record results even when the build fails?

**Principle.** `on-run-end` hooks run after every invocation, and the `results` context variable lists each node's status.

**In this project.** An `on-run-end` macro that inserts one row into `dq.dq_run_history` from `results` would record ERROR runs and close F4, without depending on the DAG.

### Q175. How are credentials handled in `profiles.yml`?

**Principle.** Use `env_var()` with defaults for local development and never commit secrets.

**In this project.** Host, port, user, password, and database all come from `CX_DB_*`, defaulting to the Compose database. `profiles.yml` sits in the repo because it holds no secret values.

### Q176. How would you set up dev and prod targets?

**Principle.** One profile, several targets with different schemas or databases, selected by `--target`.

**In this project.** There's only `dev`. I'd add `prod` pointing at a different database, and restore schema prefixes in dev (Q165).

### Q177. What do `dbt docs generate` and `serve` produce?

**Principle.** `generate` writes `manifest.json` and `catalog.json` (warehouse metadata). `serve` hosts a site with lineage and column docs.

**In this project.** `python -m pipeline docs` runs `generate`. The repository's `dbt/target` holds the recorded artefacts.

### Q178. What's in `manifest.json` and `run_results.json`?

**Principle.** The manifest is the parsed project (nodes, configs, dependencies). Run results record each node's status, timing, and failures for one invocation.

**In this project.** The recorded manifest shows 32 models, 243 tests, 4 seeds, 1 snapshot, and 6 sources. Run results show 242 pass, 37 success, and 1 warn (3 failures), which matches `PASS=279 WARN=1`.

### Q179. How would you set up slim CI?

**Principle.** Compare with production's manifest. Build only `state:modified+`, and `--defer` unmodified refs to production.

**In this project.** Store the prod `manifest.json` as an artefact, then in CI run `dbt build --select state:modified+ --defer --state prod-artifacts`.

### Q180. Would you add model contracts?

**Principle.** Contracts (dbt 1.5+) enforce column names and types (and some constraints) at build time. They suit public models consumed by other teams or tools.

**In this project.** Yes, on `mart_bi_survey` and `mart_bi_churn`, because Tableau and the browser depend on their exact columns.

### Q181. What are model versions for?

**Principle.** Publishing a breaking change as `v2` while `v1` stays available, with a deprecation date.

**In this project.** When the theme taxonomy changes, `mart_bi_survey` v2 could carry the new codes while dashboards migrate.

### Q182. How would you configure source freshness?

**Principle.** `freshness: {warn_after, error_after}` with a `loaded_at_field`, run by `dbt source freshness`.

**In this project.** Not configured. For `landing.*` I'd join to `ops.load_log` through a staging model, because landing rows don't carry a load time themselves.

### Q183. Would you use packages like dbt_utils or dbt-expectations?

**Principle.** They save code for common patterns: surrogate keys, date spines, equality tests, and distribution checks.

**In this project.** No packages are used, and everything is hand-written. `dbt_utils.date_spine` and `dbt_utils.generate_surrogate_key` would replace custom SQL, and `dbt_expectations` would add range and distribution tests.

### Q184. Would you add dbt unit tests?

**Principle.** dbt 1.8+ unit tests run a model's SQL against mocked input rows and assert the output, without real data.

**In this project.** Yes, for `mart_bi_survey` segment bands, the `dim_customer` effective-date logic, and the `mart_bi_churn` score-date rule. Those are pure logic and are fragile to edits.

### Q185. What are exposures?

**Principle.** Declarations of downstream consumers (dashboards, apps) with owners and dependencies, which show in lineage.

**In this project.** Two exposures would document that the browser viewer and the Tableau workbook depend on the two BI marts.

### Q186. Would you use the dbt Semantic Layer for NPS?

**Principle.** It defines metrics once (with MetricFlow) and serves them to BI tools consistently.

**In this project.** It would have prevented F3. NPS defined as a derived metric from promoter, detractor, and response counts, and queried by any tool, can't be averaged by mistake.

### Q187. How is Jinja used in the models?

**Principle.** For configuration, conditional SQL, references, and macros. Keep logic in SQL and control flow in Jinja.

**In this project.** `config()` blocks, `{% if is_incremental() %}`, `{{ this }}`, `{{ ref() }}`, `{{ source() }}`, and `{{ invocation_id }}`. No custom macros apart from the schema name.

### Q188. Which macros would you add?

**Principle.** Macros for repeated, error-prone logic.

**In this project.** `nps(score_col)` returning the ratio expression, `scd2_join(fact_alias, event_col)` for the interval join, and `assert_event_in_version()` as a generic test for F1.

### Q189. When would you use an ephemeral model?

**Principle.** For a CTE reused by several models that doesn't need its own relation.

**In this project.** The survey "context at score date" logic could become an ephemeral model if more marts needed it.

### Q190. Are views in raw and staging a performance risk?

**Principle.** Views recompute on every read, so a heavily reused view multiplies work.

**In this project.** `stg_transaction_line` is read by four models per build. That's negligible on 14 rows. At a million rows, materialise it or make it incremental.

### Q191. How do you test a nullable foreign key?

**Principle.** The `relationships` test ignores NULLs, so it passes when present keys match. Add `not_null` only where nulls are invalid.

**In this project.** `fact_sales_line.customer_key` is null for guest lines and passes `relationships`. The DQ FK rule also skips nulls.

### Q192. Why an accepted-values test of only `synthetic` on `data_class`?

**Principle.** A deliberate tripwire: a change in data provenance should require a code change.

**In this project.** Loading a real export fails the build until someone consciously adds `real` and reviews privacy.

### Q193. How do you deal with time-dependent tests?

**Principle.** Tests that compare to `now()` can flip with the clock. Make the reference time explicit, or accept and document it.

**In this project.** `future_date` uses `current_timestamp`. It's stable for 2010 data, but a fixture with a near-future date would pass today and fail tomorrow.

### Q194. How do you run dbt from Python?

**Principle.** Call the CLI through `subprocess`, or the programmatic `dbtRunner` (dbt 1.5+) to get results objects back.

**In this project.** `pipeline.dbt_runner` locates the `dbt` executable and runs it with `--project-dir` and `--profiles-dir`. `dbtRunner` would give per-node results for logging and the F4 fix.

### Q195. How do you pin the dbt version?

**Principle.** `require-dbt-version` in the project, plus pinned package versions in requirements.

**In this project.** `require-dbt-version: [">=1.8.0", "<2.0.0"]`. The recorded artefacts came from 1.13.0b1, a pre-release (F25). The re-run on 1.12.7 gave the same 280-node result. Pin to a stable minor version for reproducibility.

### Q196. What does `threads: 4` do?

**Principle.** It sets how many independent nodes dbt runs in parallel.

**In this project.** Dimensions build in parallel, then facts, then marts. It's not significant at fixture scale.

### Q197. How would you manage grants?

**Principle.** The `grants` config applies `GRANT SELECT` after each build, so permissions survive table recreation.

**In this project.** Not configured. I'd grant `select` on `marts` to a `bi_reader` role used by Tableau, and nothing on `landing`.

### Q198. Would the microbatch strategy fit?

**Principle.** Microbatch (dbt 1.9+) processes an incremental model in time batches defined by `event_time`, which makes backfills and retries per batch easy.

**In this project.** Partly. It fits `fact_sales_line` by invoice date for backfills, but the design deliberately uses arrival order (`load_id`) to catch late data. Microbatch with a lookback window could cover that.

### Q199. How do you debug a failing incremental model?

**Principle.** Read the compiled SQL in `target/compiled` and `target/run`, run it by hand, compare `is_incremental` and full-refresh output, and check `{{ this }}`.

**In this project.** For F1 I compared the fact's `customer_key` with the dimension interval. For F6 I ran the compiled test query with and without parentheses.

### Q200. What would you change first in the dbt project?

**Principle.** Fix correctness first, then resilience, then developer experience.

**In this project.** 1. The F1 interval test and a re-keying fix. 2. Parenthesise F6. 3. An `on-run-end` history hook (F4). 4. Contracts on the BI marts. 5. Source freshness. 6. Unit tests for the segment and Type 2 logic.

---

## D. Tableau (Q201–Q225)

> The workbook in this repository has **never been opened in Tableau**. Answers about it describe the XML.

### Q201. Live connection or extract?

**Principle.** Live queries the database on every interaction: always current, but only as fast as the database. Extracts (`.hyper`) are fast, portable snapshots, refreshed on a schedule.

**In this project.** The workbook uses live PostgreSQL connections. For sharing I'd publish an extract refreshed after the nightly build, so viewers don't need database access.

### Q202. Custom SQL or connecting to the table?

**Principle.** Custom SQL is wrapped as a subquery, which limits Tableau's optimisations and hides lineage. Prefer tables or views, and keep logic in the warehouse.

**In this project.** Both data sources are `select * from marts.mart_bi_…`. Pointing them at the tables directly would be equivalent and cleaner.

### Q203. Relationships, joins, or blends?

**Principle.** Relationships (the logical layer, Tableau 2020.2+) join at query time at the right level of detail. Physical joins flatten early and can duplicate. Blends combine data sources at the view level using a linking field.

**In this project.** Survey and Churn are separate data sources with no relationship. Relating them on `country`, `touchpoint`, `theme`, and `customer_segment` would let one filter drive both.

### Q204. Write NPS as a Tableau calculation.

**Principle.** Compute from counts so it aggregates correctly at any level.

**In this project.**

```text
(SUM(IF [nps] >= 9 THEN 1 ELSE 0 END) - SUM(IF [nps] <= 6 THEN 1 ELSE 0 END))
/ COUNT([response_id]) * 100
```

### Q205. What's wrong with `AVG([nps])`?

**Principle.** It's the mean likelihood-to-recommend score, not NPS. They move differently. A shift from 6 to 7 changes the mean but not NPS.

**In this project.** The workbook's "Mean NPS" field is `AVG([nps])`, which would show 7.5 on the fixture against a true NPS of −25 (F3).

### Q206. Give an LOD example for this data.

**Principle.** `FIXED` computes at a declared grain regardless of the view. `INCLUDE` and `EXCLUDE` adjust the view's grain.

**In this project.** Latest NPS per customer: `{FIXED [customer_id] : MAX(IF [survey_date] = {FIXED [customer_id] : MAX([survey_date])} THEN [nps] END)}`. Responses per country for an n label: `{FIXED [country] : COUNT([response_id])}`.

### Q207. Table calculations or LOD expressions?

**Principle.** Table calculations run on the aggregated result in the view (running totals, rank, percent of total). LODs run in the database at a fixed grain.

**In this project.** Month-over-month NPS change is a table calculation over the monthly NPS. Customer-level latest scores are LODs.

### Q208. What's Tableau's filter order of operations?

**Principle.** Extract filters → data source filters → context filters → FIXED LODs → dimension filters → INCLUDE and EXCLUDE LODs → measure filters → table calculation filters.

**In this project.** A country filter wouldn't change a FIXED responses-per-country calculation unless it's added to context. That matters if n labels are built with FIXED.

### Q209. How do you make filters apply across sheets and sources?

**Principle.** Set "Apply to Worksheets" to all using this data source, or to related data sources when fields are related.

**In this project.** Filter zones exist only on NPS Overview, and the worksheets have no filter definitions. The other four dashboards are unfiltered (F3). The browser applies all five filters everywhere.

### Q210. How would you add the churn model switch?

**Principle.** A parameter plus a boolean calculation used as a filter.

**In this project.** Parameter `Model` (list of three, default `logistic_regression`), calculation `[model_name] = [Model]`, filtered to True on the churn sheet. The browser already does this.

### Q211. Which dashboard actions would you add?

**Principle.** Filter and highlight actions let a click on one view drive others.

**In this project.** Clicking a touchpoint on CSAT Analysis filters Drivers. Clicking a theme on Themes filters a comment list (accepted only).

### Q212. How do you diagnose a slow dashboard?

**Principle.** Use a performance recording, then check query times, the number of marks, and calculation cost. Use extracts, fewer quick filters with "only relevant values", and less Custom SQL.

**In this project.** At fixture scale nothing is slow. The levers would be an extract and table connections instead of Custom SQL.

### Q213. How do you show small samples honestly?

**Principle.** Show n, suppress below a threshold, and grey out low-confidence marks.

**In this project.** An `IF COUNT([response_id]) >= [Min Responses] THEN [NPS] END` guard, plus n labels. "Theme = delivery → NPS −100" is one person (F15).

### Q214. What are published and certified data sources?

**Principle.** A published data source on Tableau Server or Cloud centralises connection, calculations, and extract refresh. Certification marks it as trusted.

**In this project.** Publish "CX Survey" and "CX Churn" with the NPS calculation defined once, and certify them after the browser comparison passes.

### Q215. How would you implement row-level security?

**Principle.** User filters, or an entitlement table joined on the user (`USERNAME()`), applied in a published data source.

**In this project.** Not needed for synthetic data. With real data, regional managers would see only their countries through a `country_access` entitlement table.

### Q216. `.twb` or `.twbx`, and what about credentials?

**Principle.** A `.twb` is XML with connection details. A `.twbx` packages extracts and files. Passwords aren't saved unless you choose to embed them.

**In this project.** The `.twb` names server, port, database, and user, but not the password. Viewers would be prompted.

### Q217. How do you version-control Tableau work?

**Principle.** Commit `.twb` XML, review diffs for calculations and connections, and avoid committing extracts.

**In this project.** The `.twb` is in Git, which is how F3 was found by reading its XML.

### Q218. How do you test a dashboard?

**Principle.** Reconcile tiles to SQL for known slices, check filters, and do a visual review.

**In this project.** Planned: open the workbook and compare it with the browser on the five slices in [TABLEAU_DASHBOARDS.md](TABLEAU_DASHBOARDS.md) §5 (unfiltered: 4 responses, NPS −25, CSAT 3.75).

### Q219. How do you design a KPI tile?

**Principle.** The value, the comparison (target or prior period), the trend, and n, with a definition on hover.

**In this project.** NPS tile: −25, n = 4, with a tooltip giving the formula and segment counts (0 promoters, 3 passives, 1 detractor).

### Q220. What colour and accessibility choices matter?

**Principle.** Colour-blind-safe palettes, direct labels, sufficient contrast, and never colour alone.

**In this project.** A diverging palette for detractor, passive, and promoter, with text labels on segments.

### Q221. How should Unknown members appear?

**Principle.** Visibly, labelled, and sorted last, so they're noticed but don't dominate.

**In this project.** The marts emit `Unknown` (country, touchpoint), `unknown` (theme), and `Unscored` (churn segment). Tableau should show them as explicit members with a tooltip saying why.

### Q222. How should dates come into Tableau?

**Principle.** As date types, so Tableau can build hierarchies and continuous axes.

**In this project.** `survey_month` and `score_month` are `YYYY-MM` strings. Tableau would treat them as discrete text. `survey_date` is a real date, so use it with month truncation.

### Q223. Why build a browser viewer as well as a Tableau workbook?

**Principle.** A reviewer without a Tableau licence still needs to verify the numbers.

**In this project.** Tableau Desktop wasn't available, so the browser is the verified walkthrough. It reads the same marts and computes NPS correctly.

### Q224. How would you publish and refresh on Tableau Cloud?

**Principle.** Publish data sources, schedule extract refreshes, and use Tableau Bridge for databases that aren't reachable from the cloud.

**In this project.** The PostgreSQL database is local, so Bridge (or a cloud-hosted database) would be needed. Refresh after the nightly `dbt build` succeeds.

### Q225. What would you check first when you open the workbook?

**Principle.** Connection, field types, then each calculation against SQL.

**In this project.** That it connects on 5435. That the hand-written filter zones load. That `Mean NPS` is replaced by true NPS. That totals match the browser. Then I'd apply filters to all sheets and add the model parameter.

---

## E. Machine Learning (Q226–Q250)

### Q226. How do you define churn when there's no contract?

**Principle.** In non-contractual settings, churn is the absence of activity in a window after a reference date. The window must match the purchase cycle.

**In this project.** `churned = 1` when there's no purchase in the 90 days after the score date. A purchase is a positive, non-cancelled line. A later cancellation doesn't count as activity.

### Q227. How would you choose the horizon?

**Principle.** Look at the distribution of inter-purchase times. Choose a window that most active customers repurchase within, and that leaves time to act.

**In this project.** 90 days is fixed in `contract.py`. On real Online Retail II data I'd plot gaps between invoices and pick the 80th or 90th percentile, likely with a seasonal adjustment for Q4 gift buying.

### Q228. How do you prevent leakage?

**Principle.** Every feature must be computable at the score date, and the label window must start after it.

**In this project.** Features filter `<= as_of`. The label looks at `(as_of, as_of + 90d]`. Tests prove that later events don't change features, and that customer 90001's June survey and July return are excluded from the 1 June score.

### Q229. How did you split the data?

**Principle.** Temporal splits for time-dependent problems. The training label window must close before the test score date.

**In this project.** Train at 30 June 2010 (labels to 28 September), test at 31 December 2010. The code raises if the windows overlap.

### Q230. The same customers are in train and test. Is that a problem?

**Principle.** It's fine for out-of-time validation, provided no test label leaks into training. It doesn't show generalisation to new customers.

**In this project.** All 640 customers appear in both (F23). There's no label leakage, because the train labels end before the test date. I'd add a customer-disjoint split as a second check.

### Q231. Why include a hand-written rule?

**Principle.** A simple baseline shows whether a model adds value, and keeps everyone honest.

**In this project.** `recency/(recency+45)` matches logistic regression's ranking almost exactly (PR-AUC 0.833 vs 0.834). The learned models add calibration, not ranking.

### Q232. PR-AUC or ROC-AUC?

**Principle.** ROC-AUC measures ranking across all thresholds and is insensitive to the base rate. PR-AUC focuses on the positive class and reflects the base rate, which suits "who do we call first".

**In this project.** Both are reported. PR-AUC is the selection metric. The base rate is 0.430, so a random ranking would score about 0.43.

### Q233. What is calibration, and how did you measure it?

**Principle.** A model is calibrated when predicted probabilities match observed frequencies. ECE is the size-weighted mean gap across probability bins.

**In this project.** ECE over 10 equal-width bins: recency rule 0.162, LR 0.067, GB 0.057. LR under-predicts above 0.4: for example, the 0.5–0.6 band churns at 0.771.

### Q234. Why is LR under-predicting?

**Principle.** A change in base rate between training and scoring shifts calibration even when ranking holds.

**In this project.** Churn rose from 0.308 (train) to 0.430 (test). Mean predicted churn on the test set is 0.378. Recalibrating with Platt scaling or isotonic regression on the latest labelled window would correct the level (F11).

### Q235. Why is top-decile lift identical for all three models?

**Principle.** Lift has a ceiling of 1 divided by the base rate. When every model's top decile is fully positive, lift can't discriminate.

**In this project.** All 64 top-scored customers churned for each model, so lift = 1/0.430 = 2.327 for all three. Report lift at several depths (10%, 20%, 30%) instead.

### Q236. Is "LR wins" defensible?

**Principle.** Model selection on the test set inflates the reported score. Small differences need intervals.

**In this project.** No. Bootstrap (2,000 resamples, computed for this documentation) gives LR − rule PR-AUC between −0.008 and +0.011. Selection used the test set (F10). Use a validation cutoff and prefer the simpler model when they tie.

### Q237. How did you handle missing NPS and CSAT?

**Principle.** Impute with training statistics, and consider a missingness indicator, because "no survey" is itself informative.

**In this project.** Training medians (8 and 4) are filled inside LR and GB only. The fact table keeps nulls. The detractor flag is computed before the fill, so it's 0 when there's no survey. A `has_survey` flag would make that explicit.

### Q238. Why scale features for LR and not for GB?

**Principle.** Regularised linear models are sensitive to feature scale. Trees split on thresholds and aren't.

**In this project.** A `StandardScaler` fit on training rows feeds LR. GB uses raw imputed features.

### Q239. Can you interpret the LR coefficients?

**Principle.** Only cautiously. Collinear features share credit, and signs can flip.

**In this project.** Recency is +0.77 (standardised), as expected. But `detractor_flag` is −0.38 and `frequency` is +0.23, which are counter-intuitive and come from collinearity with NPS, CSAT, and the sentiment count, and from how the panel was generated (F22). I wouldn't present them as drivers.

### Q240. Is class imbalance a concern?

**Principle.** Imbalance matters when positives are rare. Then you'd use class weights, resampling, or threshold tuning, and evaluate with PR-AUC.

**In this project.** Churn is 31–43%, which isn't severe. No reweighting is used, and PR-AUC is still the right primary metric.

### Q241. How would you deploy the model?

**Principle.** Persist the fitted pipeline with a version, score in batch on a schedule, and write the version with each score.

**In this project.** There's no stored artefact. `python -m ml.churn` refits from the seeded panel. I'd save the scaler and model with `joblib`, add `model_version` to `fact_churn_score`, and score after each nightly build.

### Q242. How would you monitor it?

**Principle.** Input drift, output distribution, calibration on matured labels, and business outcomes. Keep a holdout to measure the effect of acting on scores.

**In this project.** Monthly: base rate, mean score per model, calibration by band once 90-day labels mature, and feature PSI. Keep a 10% no-contact holdout.

### Q243. What are the limits of the synthetic panel?

**Principle.** Synthetic data validates the pipeline, not the model's real-world performance.

**In this project.** The panel makes lapsing customers drift away and generates lower NPS after long gaps. Recency is therefore the dominant signal by construction. The metrics measure how well models recover the simulator's rules.

### Q244. Why two prompts for the theme classifier?

**Principle.** Self-consistency across phrasings is a cheap uncertainty signal. Disagreement flags ambiguous comments.

**In this project.** `PROMPT_A` lists definitions. `PROMPT_B` asks for the main subject in different words. A theme is accepted only if both agree and the lower confidence is ≥ 0.6.

### Q245. How do you guarantee structured LLM output?

**Principle.** Use the provider's structured-output mode with a strict schema, then validate again in code, because providers differ in how strictly they enforce it.

**In this project.** `response_format: json_schema, strict: true`, with `additionalProperties: false`, then Pydantic with `extra="forbid"`. Anything invalid becomes `invalid_schema` with no theme.

### Q246. How would you measure the classifier?

**Principle.** Per-class precision, recall, and F1, macro F1, Cohen's kappa with the gold labels, and coverage when the system abstains.

**In this project.** The metrics code exists and passes a hand-worked example (macro F1 4/21, kappa 0.4). No live score is stored. Agreement and kappa exclude abstentions, and coverage isn't printed (F9).

### Q247. How would you set the review threshold?

**Principle.** Sweep the threshold on gold data and plot coverage against accuracy on accepted rows. Pick the point that fits review capacity.

**In this project.** 0.6 is a fixed constant, mirrored in the dbt test. LLM self-reported confidence is uncalibrated, so the sweep is needed before trusting it.

### Q248. Local model through Ollama, or a hosted API?

**Principle.** Local keeps data in-house and has no per-call cost, but quality and structured-output support vary by model. Hosted is usually stronger but sends data out.

**In this project.** The client talks to any OpenAI-compatible endpoint, and Ollama provides one, so it's a configuration change. It hasn't been tested. I'd run both on the 150 gold comments and compare coverage and accuracy.

### Q249. What about prompt injection and personal data?

**Principle.** Treat comments as untrusted input, constrain outputs, and redact personal data before external calls.

**In this project.** The schema limits output to a theme, a number, and a short rationale, so an injected instruction can't change the warehouse beyond one label. There's no redaction yet. Real comments would need it, or a local model.

### Q250. What are the ethics of using churn scores?

**Principle.** Use scores to help, not to withhold service. Watch for proxies of protected traits, and measure the effect of interventions.

**In this project.** The model card limits use to outreach ranking. No protected attributes exist in the data. A real deployment would audit scores across regions and keep a holdout.

---

## F. Data Warehouse (Q251–Q275)

### Q251. Kimball, Inmon, or Data Vault?

**Principle.** Kimball builds business-process star schemas for analysis. Inmon builds a normalised enterprise warehouse first, then data marts. Data Vault models hubs, links, and satellites for auditable, change-tolerant integration.

**In this project.** Kimball. There are four business processes, BI is the main consumer, and the landing plus `ops.load_log` layer already gives the auditability a vault would.

### Q252. Walk through the four-step dimensional design here.

**Principle.** Choose the business process, declare the grain, identify the dimensions, identify the facts.

**In this project.** Process: survey feedback. Grain: one completed response. Dimensions: customer version, date, touchpoint, survey. Facts: NPS, CSAT, five ratings, duration. The same steps produced the sales, comment-theme, and churn facts.

### Q253. Why does declaring the grain matter?

**Principle.** The grain decides which dimensions and facts are valid and prevents double counting.

**In this project.** `fact_comment_theme` is one row per response (single-label). If comments could have several themes, the grain would become response × theme, and response counts by theme would no longer add up to total responses.

### Q254. Which fact types are here?

**Principle.** Transaction (one row per event), periodic snapshot (state at regular intervals), and accumulating snapshot (one row per process instance, updated through milestones).

**In this project.** Sales lines, survey responses, and comment themes are transaction facts. Churn scores behave like a periodic snapshot per score date. An accumulating snapshot would suit order → survey invitation → response → review completion.

### Q255. Classify the measures by additivity.

**Principle.** Additive measures sum across all dimensions. Semi-additive measures sum across some (not time). Non-additive measures never sum.

**In this project.** Additive: quantity, line revenue, response counts. Non-additive: NPS, CSAT, ratings, confidence, churn probability, cancellation rate. Nothing is semi-additive yet. A balance or open-cases count would be.

### Q256. What makes a dimension conformed?

**Principle.** The same keys, attributes, and meaning wherever it's used, which allows drill-across between facts.

**In this project.** `dim_customer` and `dim_date` are shared by all facts. The bus matrix is in [STAR_SCHEMA.md](STAR_SCHEMA.md) §2.

### Q257. Surrogate or natural keys?

**Principle.** Surrogate keys decouple the warehouse from source changes and enable Type 2 history. Natural keys stay as attributes.

**In this project.** `customer_key` (snapshot hash), `product_key` (md5), and `date_key` (YYYYMMDD) are surrogates. `customer_id` and `stock_code` are kept beside them. Hash keys need no sequence and are identical across environments.

### Q258. Which SCD types do you know, and which are used?

**Principle.** Type 0 (fixed), 1 (overwrite), 2 (new row), 3 (previous-value column), 4 (history table), 6 (1+2+3 hybrid).

**In this project.** Type 2 for customer country. Type 1 for product description. Type 0 in effect for seeded touchpoints and themes. A Type 6 "current country" column on `dim_customer` would let reports choose history or current view.

### Q259. Why a half-open interval and a `9999-12-31` end?

**Principle.** Half-open intervals tile without gaps or overlaps. A far-future sentinel avoids NULL handling in range joins.

**In this project.** `effective_from <= t < effective_to`, open version ending `9999-12-31`, plus a test that versions don't overlap.

### Q260. Late-arriving facts or late-arriving dimensions?

**Principle.** A late fact arrives after its dimension version exists: look up by event time. A late dimension change arrives after facts that should have used it: re-key those facts, or design so it doesn't matter.

**In this project.** Late facts work. Late dimension changes don't re-key existing facts (F1).

### Q261. Where are degenerate dimensions?

**Principle.** A transaction identifier with no attributes of its own, kept on the fact.

**In this project.** `invoice` on `fact_sales_line`, the focal `invoice` on `fact_survey_response`, and `response_id` on the theme fact.

### Q262. Would you add a junk dimension?

**Principle.** It combines low-cardinality flags and codes into one small dimension to tidy facts.

**In this project.** `review_status`, `review_reason`, `sentiment`, and `comment_present` on `fact_comment_theme` could become a `dim_comment_profile` of about 30 combinations.

### Q263. Is any dimension role-playing?

**Principle.** One physical dimension used in several roles, for example order date and ship date.

**In this project.** `dim_date` plays invoice date and survey start date, but each fact has only one date role. Adding an `order_date_key` to the survey fact would make it role-playing within one fact.

### Q264. Would a factless fact help?

**Principle.** It records events or coverage with no measures, for example invitations sent.

**In this project.** A `fact_survey_invitation` (customer, invoice, sent date) would allow response-rate analysis, which today's design can't do because only completed responses exist.

### Q265. What's the right way to use Unknown members?

**Principle.** Keep a `-1` row in each dimension, map unmatched or missing keys to it, and flag them with a WARN rule.

**In this project.** `dim_touchpoint` has `-1 Unknown`, but the fact inner-joins by name, so unmatched rows drop and fail reconciliation instead (F19). Guest lines use a null `customer_key` rather than an Unknown customer.

### Q266. How would you model several themes per comment?

**Principle.** A bridge table between the fact and the dimension, with weighting factors if you need to allocate measures.

**In this project.** A `bridge_comment_theme(response_id, theme_key, weight)`, with weights summing to 1 per response, keeps response counts additive when comments mention delivery *and* returns.

### Q267. When would you snowflake a dimension?

**Principle.** Rarely: when a sub-dimension is large, shared, and changes independently. Otherwise flatten for usability.

**In this project.** Not needed. A product category hierarchy from Online Retail II descriptions would stay flattened in `dim_product`.

### Q268. Star schema or one big table for BI?

**Principle.** Stars are flexible and governed. Wide tables are fast and simple for one tool. Many teams do both: a star in core and wide marts on top.

**In this project.** Exactly that. Core is a star, and `mart_bi_survey` and `mart_bi_churn` are wide marts shaped for the dashboards.

### Q269. How does this map to a medallion architecture?

**Principle.** Bronze = raw ingested, silver = cleaned and conformed, gold = business-ready.

**In this project.** Bronze: `landing` and `raw`. Silver: `staging`, `snapshots`, and `core`. Gold: `marts`. Quality: `dq` across layers.

### Q270. Lakehouse or warehouse for this workload?

**Principle.** Choose by data shape and workloads. A lakehouse suits large semi-structured data and ML on the same storage. A warehouse suits governed SQL analytics.

**In this project.** Small, structured, and SQL-centric, so a warehouse. Adding raw comment text at scale, embeddings, or model training on big feature tables would tilt towards a lakehouse.

### Q271. How would you partition and cluster at scale?

**Principle.** Partition by date for pruning and lifecycle, cluster by the most selective join or filter key.

**In this project.** `fact_sales_line`: partition by invoice month, cluster by `customer_key`. `fact_churn_score`: partition by score date. Dimensions stay unpartitioned.

### Q272. How long would you keep history?

**Principle.** Set retention per layer according to legal and analytical needs, and document it.

**In this project.** Landing and the snapshot keep everything. That's fine for synthetic data. With real data I'd set comment-text retention (for example 24 months), keep aggregated facts longer, and purge personal data on request.

### Q273. Where does a semantic layer fit?

**Principle.** Between the warehouse and BI tools, defining metrics and joins once.

**In this project.** NPS defined once would have prevented the Tableau and browser disagreement (F3). dbt's Semantic Layer or Tableau published data sources are the options.

### Q274. What governance would you add?

**Principle.** Owners, data classification, access policies, documentation, and change control.

**In this project.** Model owners in YAML, classification tags (personal data on comment text and customer id), a `bi_reader` role on marts, and contracts on the two BI marts.

### Q275. How would this warehouse grow to ten sources?

**Principle.** Conformed dimensions, a bus matrix, standard ingestion patterns, and automated tests per layer.

**In this project.** Reuse the loader pattern (checksum, hash key, load log) per source. Extend the bus matrix with support tickets, web sessions, and returns as their own facts. Keep `dim_customer` conformed, fix F1 first, and orchestrate with per-source freshness.
