# Comment Classification

**Two prompts, one schema, and a review queue for survey comments**

> **Evidence boundary.** The classifier code, prompts, schema, and decision rules are **implemented** and covered by 15 unit tests. The tests that exercise the client use a stub transport or a fake client instead of a model. **No language model has been called** on the gold set or the fixture, and no live accuracy is stored. The four fixture classifications were written **by hand** (`model_name` = `manual` or `blank_comment`). The client targets any OpenAI-compatible endpoint and defaults to `gpt-4o-mini`. Ollama isn't mentioned in the repository, and running against it **hasn't been tried**.

---

## 1. Taxonomy

| Code | Label it when the comment is about | Gold examples |
| --- | --- | ---: |
| `delivery` | Shipping, courier, tracking, arrival time, damage in transit | 22 |
| `quality` | The product itself: materials, finish, mismatch with the description | 22 |
| `value` | Price, or whether the purchase was worth the money | 22 |
| `support` | A person on the support team: a call, a chat, an email reply | 21 |
| `website` | The site, the app, search, or checkout | 21 |
| `returns` | A refund, an exchange, or sending goods back | 21 |
| `other` | General praise, thanks, or no single subject above | 21 |

Tie-break rule from the label guide: when a comment has two subjects, label the one the customer wants dealt with. "Send this chipped mug back" is `returns`. "The mug arrived cracked" is `quality`.

The generator seeds a **different** six-theme list (`delivery`, `product_quality`, `value_for_money`, `support`, `website`, `loyalty`). The warehouse keeps both: `seed_theme_code` (generator truth for the synthetic comment) and `theme_key` (classifier output). No mapping between them is defined, so the seed can't be used directly as a gold label.

## 2. Pipeline

```mermaid
flowchart TD
  C[Q9 comment] --> B{blank?}
  B -->|yes| BL[theme other · confidence 0<br/>pending_review · low_confidence<br/>model_name blank_comment<br/>no model call]
  B -->|no| PA[PROMPT_A<br/>defines the 7 themes]
  B -->|no| PB[PROMPT_B<br/>names the main subject in other words]
  PA --> V1[Pydantic ThemeClassification]
  PB --> V2[Pydantic ThemeClassification]
  V1 --> D{decide}
  V2 --> D
  D -->|either invalid| R1[pending_review · invalid_schema · no theme]
  D -->|themes differ| R2[pending_review · prompt_disagreement · no theme]
  D -->|agree, min confidence < 0.6| R3[pending_review · low_confidence · agreed theme]
  D -->|agree, min confidence ≥ 0.6| OK[accepted · agreed theme]
```

| Control | Setting | Why |
| --- | --- | --- |
| Temperature | `0` | Reduces run-to-run variation. It doesn't guarantee identical outputs across model versions |
| Output format | `response_format: json_schema`, `strict: true`, schema name `comment_theme` | The model must return `theme` (enum of 7), `confidence` (0–1), and `rationale` (1–400 chars), with no extra keys |
| Second validation | Pydantic `ThemeClassification` with `extra="forbid"`, a finite-confidence validator, and literal themes | Catches a provider that ignores or loosely applies the schema |
| Two prompts | Different wording of the same task | Agreement is a cheap self-consistency check. Disagreement routes to a person |
| Published confidence | The **lower** of the two prompt confidences | Conservative |
| Threshold | 0.6 (`CONFIDENCE_THRESHOLD`, mirrored in the dbt test) | Below it, the agreed theme is published but marked for review |

## 3. Decision table

| Prompt A | Prompt B | review_status | review_reason | Published theme | Published confidence |
| --- | --- | --- | --- | --- | --- |
| invalid | any | pending_review | invalid_schema | none | 0 |
| any | invalid | pending_review | invalid_schema | none | 0 |
| theme X | theme Y ≠ X | pending_review | prompt_disagreement | none | min(a, b) |
| theme X, a | theme X, b, min(a,b) < 0.6 | pending_review | low_confidence | X | min(a, b) |
| theme X, a | theme X, b, min(a,b) ≥ 0.6 | accepted | | X | min(a, b) |
| (blank comment) | | pending_review | low_confidence | `other` | 0 |

`assert_comment_theme_matches_seed` enforces the same rules in the warehouse. For example, an accepted row must have agreeing prompts and confidence ≥ 0.6, and an `invalid_schema` row must have no theme.

## 4. Configuration

| Variable | Default | Ollama example (not run) |
| --- | --- | --- |
| `CX_LLM_BASE_URL` | `https://api.openai.com/v1/chat/completions` | `http://localhost:11434/v1/chat/completions` |
| `CX_LLM_MODEL` | `gpt-4o-mini` | A locally pulled model, for example `llama3.1:8b` |
| `CX_LLM_API_KEY` or `OPENAI_API_KEY` | required | Any value. Ollama ignores it, but the client refuses to start without one |

```bash
python -m ml.themes classify \
  --survey data/inbox/customer_satisfaction_survey.csv \
  --output data/inbox/comment_classification.csv
```

Ollama documents an OpenAI-compatible endpoint that accepts `response_format`, and says structured outputs work through it. Whether a given local model honours the **strict** `json_schema` form reliably should be checked with a smoke test before relying on it. The Pydantic validation and the `invalid_schema` route are the safety net if it doesn't. A local model keeps comments on the machine, which matters for real customer text.

## 5. Warehouse integration

| Object | Content |
| --- | --- |
| `landing.comment_classification` | One row per `response_id`, with both prompts' themes and confidences and the model name |
| `core.fact_comment_theme` | Classified theme (`theme_key`), seed theme, sentiment (from the manifest), review fields |
| `marts.theme_review_queue` | Every `pending_review` row with its comment, seed, prompts, confidences, and reason. 2 rows on the fixture |
| `marts.theme_summary` | Accepted and pending counts and mean accepted confidence per theme. Fixture: `delivery` 1 accepted (0.95), `other` 1 accepted (0.70) and 2 pending |
| `marts.mart_bi_survey.theme` | Classified theme, or `unknown` when none was published. Pending themes are included |

Fixture decisions (hand-written):

| Customer | Comment | Theme | Status |
| --- | --- | --- | --- |
| 90002 | "The parcel arrived late and the box was badly crushed." | delivery | accepted (prompt confidences 0.95, 0.97 entered by hand) |
| 90003 | "Nothing stood out, but I would not rule out another order." | other | accepted (0.70, 0.74 entered by hand) |
| 90001 | blank | other | pending_review, low_confidence |
| 90004 | blank | other | pending_review, low_confidence |

The prompt columns on the two accepted rows look like model output but were typed in so the rows satisfy the acceptance rule (F24). They shouldn't be read as model behaviour.

## 6. Evaluation

### What exists

| Asset | Content |
| --- | --- |
| `ml/themes/gold.csv` | 150 hand-written comments (`G001`–`G150`) with one label each. Not copied from the generator's template bank |
| `ml/themes/metrics.py` | Per-theme precision, recall, F1. Macro F1 over all 7 themes. Accuracy. Percent agreement. Cohen's kappa |
| `python -m ml.themes evaluate --predictions <csv>` | Scores a file with `comment_id` and `theme` (and optionally both prompt themes) against the gold set |
| Harness check | Gold scored against itself: macro F1, agreement, and kappa all 1 |
| Worked example | Gold `delivery, delivery, quality` vs predictions `delivery, quality, quality`: per-class F1 2/3 and 2/3, macro F1 4/21 (averaged over all 7 themes), agreement 2/3, kappa 0.4 |

### What doesn't exist (F9)

| Gap | Detail |
| --- | --- |
| No live score | No model output on the gold set is stored. The harness check proves the arithmetic, not the classifier |
| No tool to classify the gold set | `classify` reads a Qualtrics export and writes `response_id`/`theme_code`. `evaluate` expects `comment_id`/`theme`. Getting a live score needs a small adapter |
| Abstentions inflate agreement and kappa | `evaluate` counts abstentions as misses in F1, but computes agreement and kappa only on rows with a prediction. Coverage isn't printed |
| Confidence isn't calibrated | Self-reported LLM confidence is a weak signal. The 0.6 threshold wasn't tuned on data |
| No cost or latency figures | Two calls per comment, unmeasured |

### Recommended evaluation protocol

1. Wrap `gold.csv` as a two-column survey, or add `classify --gold`, writing `comment_id, theme, prompt_a_theme, prompt_b_theme, confidence, review_status`.
2. Report **coverage** (share accepted), **accuracy on accepted rows**, macro F1 with abstentions as misses, and prompt-pair kappa.
3. Sweep the threshold from 0.5 to 0.9 and plot coverage against accepted-row accuracy. Pick the threshold with the review team's capacity in mind.
4. Store the run (model name, date, prompts hash, metrics) next to `eval.md`, and repeat when the model changes.
5. Compare a hosted model with a local Ollama model on the same 150 comments before choosing.

## 7. Human review loop

```mermaid
flowchart LR
  Q[theme_review_queue] --> P[Reviewer decides theme]
  P --> F[Corrected classification CSV]
  F --> L{loader}
  L -->|today| X[ON CONFLICT DO NOTHING<br/>inserted 0 · decision lost]
  L -.proposed.-> V[versioned row<br/>response_id + review_version]
  V -.-> S[stg picks latest version] -.-> FT[fact_comment_theme updated]
```

Today the queue is read-only. A corrected file loads with `inserted=0 skipped=4`, and the fact doesn't change (probe, F2). Versioning the classification, as in [INCREMENTAL_ETL.md](INCREMENTAL_ETL.md) §5, closes the loop. Keep `model_name='human_review'` and a reviewer id for audit.

## 8. Risks and mitigations

| Risk | Mitigation in place | Still needed |
| --- | --- | --- |
| Hallucinated or off-list theme | Strict schema plus Pydantic literal | — |
| Prompt sensitivity | Two prompts must agree | Measure prompt-pair kappa on gold |
| Overconfident model | Minimum of two confidences, 0.6 threshold | Calibrate on gold. Threshold sweep |
| Blank comments counted as a theme | Marked `pending_review` | A `no_comment` code, so the Themes view doesn't count blanks as `other` (F12) |
| Personal data in comments sent to a third-party API | Synthetic text only today | Redaction before the call, or a local model (Ollama) |
| Model drift | `model_name` stored per row | Re-run the gold evaluation on every model change |
| Prompt injection inside a comment | Schema limits the output to a theme, a number, and a sentence | The rationale is free text. Don't render it as HTML |
