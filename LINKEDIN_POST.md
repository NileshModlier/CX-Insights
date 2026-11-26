# LinkedIn Post

**Drafts for sharing CX Insights**

> **Evidence boundary.** The posts describe a portfolio project on synthetic data. Keep the qualifiers ("synthetic", "Qualtrics-format", "Tableau workbook") if you edit them. Don't add Ollama, production use, a theme-accuracy figure, or business impact.

---

## Main post (about 230 words)

I finished CX Insights, a customer-experience warehouse that puts survey feedback and purchase history on one customer key and one timeline.

What's in it:
• PostgreSQL + dbt star schema with a Type 2 customer dimension, so every survey reports the country the customer had when they answered
• An idempotent loader: file checksums plus hashed row keys. Loading the same files twice inserts 0 rows
• Data quality inside the build: 243 dbt tests and an 8-rule catalogue. A fresh build passes 279 checks with one expected warning (genuine returns)
• A two-prompt LLM comment classifier with a strict JSON schema and a review queue
• Churn models on a temporal split, with every model's score stored side by side

The part I learned most from was reviewing my own work. I probed the pipeline and wrote up 28 findings. My favourite: a customer's country change that arrives late creates the right new version, but surveys already loaded keep the old one. All 280 checks still passed. The fix is a test that every fact's event time falls inside its dimension version, plus re-keying.

I also checked whether my "best" churn model was really best. Bootstrapping the holdout showed logistic regression and a one-line recency rule are statistically tied.

All data is synthetic. The Tableau workbook hasn't been opened yet, and I haven't published a classifier accuracy, because I haven't run it against a model.

#DataEngineering #AnalyticsEngineering #dbt #PostgreSQL #CustomerExperience

## Short version (about 90 words)

New portfolio project: CX Insights, a PostgreSQL + dbt warehouse that joins survey feedback to purchase history on one timeline, with NPS, CSAT, comment themes, and churn risk.

Highlights: idempotent loads (0 rows on a repeat), Type 2 customer history, 279 in-build quality checks passing, and churn models on a temporal split.

Best lesson: my own probes found a late-arriving dimension bug that every test missed. Write-up and fixes are in the repo.

Synthetic data throughout.

#dbt #DataEngineering #AnalyticsEngineering

## Comment-ready answers

| If someone asks | Reply |
| --- | --- |
| "Is this real data?" | No. A synthetic fixture in the Online Retail II layout and a generated Qualtrics-format survey. The loader reads the real UCI workbook, but it isn't in the repo |
| "Which LLM?" | Any OpenAI-compatible endpoint. Default `gpt-4o-mini`. I haven't run it on the gold set yet |
| "What does the dashboard look like?" | The browser viewer is verified. The Tableau workbook is written but not opened, so I'm not sharing a Tableau screenshot |
| "How accurate is the churn model?" | PR-AUC 0.834 on a synthetic holdout, and tied with a recency rule. The point was the method, not the number |
