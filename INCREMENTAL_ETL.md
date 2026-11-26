# Incremental ETL

**How files become facts exactly once**

> **Evidence boundary.** The loader and dbt incremental logic were **run** on 25 November 2026 against the **synthetic** fixture: a first load, a repeat load, and two probe databases. The repository's own tests also cover overlapping files and repeated tuples. Nothing here has run on the full 1,067,371-line Online Retail II workbook.

---

## 1. Pipeline sequence

```mermaid
sequenceDiagram
  participant CLI as python -m pipeline run
  participant LD as pipeline.load
  participant LOG as ops.load_log
  participant LAND as landing.*
  participant DBT as dbt build
  participant DQ as dq.*
  CLI->>LD: load_transactions / survey / manifest / classifications / churn_scores
  LD->>LD: SHA-256 of file bytes
  LD->>LOG: already loaded with this checksum?
  alt checksum seen with status loaded
    LD->>LOG: insert skipped_duplicate (0 read, 0 inserted)
  else new bytes
    LD->>LD: parse and validate (headers, enums, churn probability range)
    LD->>LOG: insert loaded (rows_read, watermark)
    LD->>LAND: INSERT … ON CONFLICT (key) DO NOTHING, 2,000 rows per batch
    LD->>LOG: rows_inserted, rows_skipped, finished_at
  end
  Note over LD,LOG: one transaction per file
  CLI->>DBT: seeds → raw/staging views → snapshot → dims → incremental facts → marts → dq
  DBT->>DQ: rule views, row counts, append run history
  DBT-->>CLI: non-zero exit on any ERROR test
```

## 2. Loader controls

| Control | Implementation | Purpose |
| --- | --- | --- |
| File identity | `sha256` over 1 MB chunks | Recognise identical bytes without parsing |
| Duplicate file | Lookup on (`source_name`, `file_checksum`, `status='loaded'`). Plus a **partial unique index** `uq_load_log_loaded_checksum … where status = 'loaded'` | The lookup skips cheaply. The index prevents two concurrent loaders both recording `loaded` for the same bytes |
| Row identity, sales | `line_hash` = SHA-256 of invoice, stock code, quantity, price (6 dp), timestamp, customer, country, **occurrence** | Same line in a later file collides. Two identical lines in one file both load |
| Row identity, survey | `response_id` | Qualtrics key |
| Row identity, churn | (`customer_id`, `score_date`, `model_name`) | One score per model and date |
| Insert | `INSERT … ON CONFLICT DO NOTHING` | Idempotent at row level |
| Atomicity | One SQLAlchemy transaction per file, covering the log row and the inserts | A failed parse leaves nothing behind |
| Watermark | Latest business timestamp in the file (invoice, recorded date, or score date). Recorded only on `loaded` | Operational high-water mark per source |
| Validation | Online Retail II headers (Online Retail I is rejected), Qualtrics three-row header contract and column count, theme and status enums, churn model names, probability in 0–1. Survey score ranges are **not** checked at load. dbt catches them | Bad files fail before landing |

The watermark is **informational**. It isn't used as an insert filter, so an older line in a new file still loads when its hash is new. That's deliberate for late-arriving data, and the repository's overlap test covers it.

## 3. Proof of idempotency (Run)

| Run | transactions | survey | manifest | classifications | churn_scores | dbt build |
| --- | --- | --- | --- | --- | --- | --- |
| First load | loaded, 14 read, 14 inserted | loaded 4/4 | loaded 4/4 | loaded 4/4 | loaded 6/6 | 279 pass, 1 warn |
| Same files again | skipped_duplicate, 0/0 | skipped_duplicate | skipped_duplicate | skipped_duplicate | skipped_duplicate | 279 pass, 1 warn. Fact counts unchanged |

Repository tests (Tested):

| Test | Shows |
| --- | --- |
| `test_repeated_business_tuple_gets_a_second_hash` | Two identical lines in one file get occurrence 1 and 2 |
| `test_duplicate_file_does_not_move_the_watermark` | `skipped_duplicate` leaves the source watermark alone |
| `test_overlapping_file_inserts_only_new_lines` | A new file with one old and one new line inserts 1, skips 1 |
| `test_incremental_load_scd_and_fact_consistency` | End to end: reload, overlap, Type 2 version, fact counts reconcile with landing |

## 4. dbt incremental layer

| Model | Strategy | Key | Filter on incremental runs |
| --- | --- | --- | --- |
| `fact_sales_line` | `delete+insert` | `line_hash` | `load_id > max(load_id)` in the fact |
| `fact_survey_response` | `delete+insert` | `response_id` | same |
| `fact_comment_theme` | `delete+insert` | `response_id` | same, on the classification `load_id` |
| `fact_churn_score` | `delete+insert` | (`customer_id`, `score_date`, `model_name`) | same |
| `dq_run_history` | `append` | none | `invocation_id` not already present |
| `customers_snapshot` | dbt snapshot, `check` on `country` | `customer_id` | Compares with the open row |

Why `load_id` and not a timestamp: it's monotonic, it's assigned at load time rather than event time, and it ties every fact row back to `ops.load_log`. A late-arriving event in a new file has a new `load_id`, so it's picked up even when its business date is old.

Why `delete+insert` on PostgreSQL: it honours `unique_key` with a plain `DELETE` then `INSERT`, which works on every PostgreSQL version. On Snowflake, BigQuery, or Databricks, `merge` is the usual equivalent.

## 5. Failure modes and how the design handles them

| Scenario | What happens | Status |
| --- | --- | --- |
| Same file twice | `skipped_duplicate`, nothing parsed | Run |
| New file overlapping old lines | Old hashes skipped, new hashes inserted | Tested |
| Two identical lines in one invoice | Both kept (occurrence) | Tested |
| Process dies mid-file | Transaction rolls back. Log row and inserts both vanish | By design |
| Bad header or enum | Exception before any insert | Tested (generator, themes) |
| Late-arriving line with an old date | Inserted. Facts pick it up by `load_id`. **Existing facts aren't re-keyed** if it moves a version boundary | Probe, F1 |
| Corrected classification for an existing response | **Skipped** by `ON CONFLICT DO NOTHING`. The fact never changes | Probe, F2 |
| Classification arrives before its survey | Dropped by the fact's inner join. If a later classification file is processed first, the early rows fall below the high-water mark and are never picked up | Reasoned, F20. Reconciliation would fail the build |
| Load fails during parsing | Transaction rolls back, so no `failed` row is written to `load_log` | F17 |
| Same file checked out on Windows and Linux | Different bytes (CRLF vs LF), so different checksums. Row hashes still prevent duplicate lines | F16 |

### Probe: a reviewed classification (F2)

A reviewer changes response `R_MtECqOxSF2O3GYR` from `pending_review / other` to `accepted / returns`, and the corrected file is loaded:

```text
classifications: loaded read=4 inserted=0 skipped=4
dbt build: PASS=279 WARN=1 ERROR=0
fact_comment_theme R_MtECqOxSF2O3GYR → pending_review, model_name blank_comment   (unchanged)
```

Fix: version the classification. Add `classified_at` or `review_version` to the landing key (`response_id`, `version`), keep history, and select the latest version in `stg_comment_classification`. The fact's `delete+insert` on `response_id` then replaces the old decision correctly.

## 6. Backfill and recovery runbook

| Situation | Command |
| --- | --- |
| Rebuild everything from landing | `dbt build --full-refresh --project-dir dbt --profiles-dir dbt` |
| Re-key facts after a dimension correction (F1) | `dbt build --full-refresh -s fact_sales_line+ fact_survey_response+ fact_comment_theme+ fact_churn_score+` |
| Remove a bad landing file | `delete from landing.<table> where load_id = :id`, then mark the log row (for example `status='reverted'`) and run `--full-refresh` on the affected fact |
| Reload a file that was reverted | Works, because the partial unique index only covers `status='loaded'` |
| Check what landed | `select source_name, status, rows_read, rows_inserted, rows_skipped, watermark_value from ops.load_log order by load_id` |

The snapshot isn't rebuilt by `--full-refresh`. Dropping it loses customer history, so back it up first.

## 7. Scaling to Online Retail II

| Concern | Today | At 1.07 M lines |
| --- | --- | --- |
| Parsing | `openpyxl` read-only, but every row is collected into Python lists | Memory-heavy at a million rows. Stream rows into the loader, or convert the workbook to CSV first |
| Insert | 2,000-row `INSERT … VALUES` batches | About 534 batches. `COPY` into a temp table, then `INSERT … SELECT … ON CONFLICT`, would be much faster |
| Inserted count | `count(*)` before and after on the whole table (F18) | Two full scans per file. Use `RETURNING` or the statement row count |
| Hash key | 64-character text primary key | Larger index than an integer. Acceptable |
| dbt facts | Incremental by `load_id`, with an index on landing `load_id` | Fine |
| `stg_customer` | View over all lines with a window function | Recomputed each build. Materialise it if builds slow down |

## 8. Recommendations

1. Version classifications so reviews flow back (F2).
2. Re-key facts, or resolve versions in marts, when the customer dimension changes (F1).
3. Log failed loads in a separate transaction (F17).
4. Use `RETURNING` for inserted counts (F18).
5. Add `.gitattributes` with `* text eol=lf` for data files (F16).
6. Put the five loads and the build under an orchestrator with retries and alerting on `dq_run_history`.
