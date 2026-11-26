# Resume Bullets

**CX Insights · accurate lines for a resume or application**

> **Evidence boundary.** Every bullet is true of the repository on synthetic data. Don't add "production", "deployed", "real customers", business impact numbers, "Ollama", "Tableau dashboards built and published", or a theme-classifier accuracy figure. None of those is supported.

---

## Project line

**CX Insights** (portfolio project) · PostgreSQL, dbt, Python, scikit-learn, Tableau workbook, Qualtrics-format data

## Analytics engineer or data engineer

- Built a PostgreSQL star schema in dbt (32 models, 4 incremental facts, a Type 2 customer dimension) that joins retail transactions to survey responses on one customer key and one timeline.
- Made ingestion idempotent with SHA-256 file checksums, hashed row keys, and conflict-free inserts. A repeated load inserted 0 rows and the build result was unchanged.
- Put data quality inside the build: 243 dbt tests plus an 8-rule catalogue with exceptions, landing-to-fact reconciliation, and run history. A fresh build passes 279 checks with 1 expected warning.
- Converted dbt snapshot time to business time so each survey and sale joins the customer version in effect at the event.
- Reviewed my own pipeline with targeted probes and documented 28 findings, including a late-arriving dimension case that all 280 checks missed, with fixes and tests for each.

## Data scientist or ML engineer

- Trained recency-rule, logistic-regression, and gradient-boosting churn models on a temporal split with as-of features. Logistic regression reached PR-AUC 0.834 and ECE 0.067 on a synthetic 640-customer holdout. I showed by bootstrap that it was statistically tied with the rule.
- Designed an LLM comment classifier with two prompts, a strict JSON schema, Pydantic validation, and a confidence-gated review queue, and built a 150-comment gold set and scoring harness for evaluating it.
- Wrote a leakage-free synthetic survey generator in Qualtrics export format, with a validator that replays every response from its point-in-time snapshot.

## BI developer

- Defined NPS, CSAT, driver, theme, and churn measures over two BI marts. Built a browser dashboard with five shared filters and a model switch, and wrote a Tableau workbook against the same marts.

## One-line versions

- Built an idempotent PostgreSQL and dbt customer-experience warehouse with Type 2 history and in-build data quality (279 checks passing) on synthetic retail and survey data.
- Joined survey feedback to purchase history on one timeline, and scored 90-day churn on a temporal split with calibrated models.

## Interview framing

> "It's a portfolio project on synthetic data. It reproduces exactly from a clean database. The Tableau workbook hasn't been opened and the LLM classifier hasn't been run against a model, so I don't quote figures for either. The part I'd most like to discuss is a late-arriving dimension bug my tests missed, and how I'd fix it."

## Accuracy checklist

| Before using a bullet, check | Why |
| --- | --- |
| No "production", "deployed", or "real customers" | Synthetic data, local runs |
| No theme accuracy figure | No live model score exists |
| "Tableau workbook", not "Tableau dashboards delivered" | Never opened in Tableau |
| No "Ollama" | Not in the code. The client is OpenAI-compatible |
| "Qualtrics-format", not "Qualtrics integration" | Generated file, no Qualtrics account or API |
| Churn metrics say "synthetic holdout" | 640-customer simulated panel |
| No business impact numbers ("reduced churn by…") | No baseline or intervention exists |
