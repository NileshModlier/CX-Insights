# Comment themes

CX Insights phase M4 labels each survey comment with one theme. The label set is `delivery`, `quality`, `value`, `support`, `website`, `returns`, and `other`.

Churn scoring and the dashboards come in later phases. This file covers the theme labels only.

## Gold set

`ml/themes/gold.csv` holds 150 comments labelled by hand. Each row is `comment_id`, `comment_text`, and `theme`. The comments are not copied from the M1 template bank.

| Theme | Comments |
| --- | --- |
| delivery | 22 |
| quality | 22 |
| value | 22 |
| support | 21 |
| website | 21 |
| returns | 21 |
| other | 21 |

A comment is labelled with the subject it is actually about:

| Theme | Label it when the comment is about |
| --- | --- |
| delivery | Shipping, the courier, tracking, arrival time, or damage that happened in transit. |
| quality | The product itself: materials, finish, or a mismatch with the description. |
| value | The price, or whether the purchase was worth the money. |
| support | A person on the support team: a call, a chat, or an email reply. |
| website | The site, the app, search, or checkout. |
| returns | A refund, an exchange, or sending the goods back. |
| other | General praise, a thanks, or a comment with no single subject above. |

If a comment mentions two subjects, the label is the one the customer is asking to be dealt with. "Send this chipped mug back" is `returns`. "The mug arrived cracked" is `quality`.

## Model call

Classification uses an OpenAI-compatible chat completion.

- Temperature is `0`.
- `response_format` is `json_schema`, strict, named `comment_theme`.
- The schema requires `theme` (one of the seven values), `confidence` (a number from 0 to 1), and `rationale` (a sentence of 1 to 400 characters). No extra keys are allowed.
- The same JSON is parsed with `ThemeClassification` in Pydantic. A value the schema describes and Pydantic rejects, such as confidence above 1 or a theme outside the seven, is an invalid output.

Two prompts are sent for every non-blank comment. `PROMPT_A` defines the themes. `PROMPT_B` asks for the main subject in different words. The client reads `CX_LLM_API_KEY` or `OPENAI_API_KEY`, `CX_LLM_MODEL` (default `gpt-4o-mini`), and `CX_LLM_BASE_URL`.

```text
python -m ml.themes classify --survey data/inbox/customer_satisfaction_survey.csv --output data/inbox/comment_classification.csv
```

A blank comment is not sent to the model. It is stored as theme `other`, confidence `0`, and review reason `low_confidence`.

## Review queue

| Condition | review_reason | Published theme |
| --- | --- | --- |
| Either prompt is not valid JSON or fails Pydantic | invalid_schema | none |
| Both prompts are valid and name different themes | prompt_disagreement | none |
| Both prompts agree and the lower confidence is below 0.6 | low_confidence | the agreed theme |
| Both prompts agree and the lower confidence is at least 0.6 | none | the agreed theme, status `accepted` |

The published confidence is the lower of the two prompt scores. `marts.theme_review_queue` lists every `pending_review` row. `marts.theme_summary` counts accepted and pending rows for each theme. `fact_comment_theme` keeps the M1 seed on `seed_theme_code` and the classified theme on `theme_key`.

The four fixture responses in `data/inbox/comment_classification.csv` were adjudicated by hand so a warehouse build does not call the model. The late crushed parcel is accepted as `delivery`. The comment with no specific subject is accepted as `other`. The two blank comments wait on the review queue.

Load that file with the survey, then build:

```text
python -m pipeline run --transactions data/reference/transactions_fixture.csv --survey data/inbox/customer_satisfaction_survey.csv --manifest data/inbox/customer_satisfaction_survey_manifest.csv --classifications data/inbox/comment_classification.csv
```

## Scores

Precision, recall, and F1 are computed for each of the seven themes. A prediction that names the theme and matches the gold label is a true positive. A prediction that names the theme for a different gold label is a false positive. A gold label with any other prediction, including no prediction, is a false negative. A theme with no positive predictions has precision 0. A theme with no gold rows has recall 0. F1 is zero when precision and recall are both zero.

Macro F1 is the unweighted mean of the seven F1 scores, including themes that do not appear in the scored file.

Agreement is the share of rows where the two label lists are equal. Cohen's kappa uses the same rows:

```text
kappa = (observed agreement - expected agreement) / (1 - expected agreement)
```

Expected agreement is the sum, over themes that appear, of the share of that theme in the first list times its share in the second. When the two lists are identical, kappa is 1.

Prompt agreement uses the same two formulas on `prompt_a_theme` and `prompt_b_theme` for rows where both values are valid themes. That is the measure of prompt disagreement before the review rule removes those rows.

Score a prediction file that has `comment_id` and `theme`:

```text
python -m ml.themes evaluate --predictions path/to/predictions.csv
```

Add `prompt_a_theme` and `prompt_b_theme` to include prompt agreement. Scoring the gold file against itself is the check that the arithmetic is wired up: macro F1, agreement, and kappa are all 1. A live model score is produced by the command above after `classify` has been run. It is not stored in this file, because a number from a model call would change when the model changes.

`tests/test_themes.py` checks the gold-set counts, the review rules, the temperature and schema on the request, and a hand-worked example: gold `delivery, delivery, quality` against predictions `delivery, quality, quality` has delivery F1 of 2/3, quality F1 of 2/3, macro F1 of 4/21, agreement of 2/3, and kappa of 0.4.
