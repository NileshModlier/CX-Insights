# CX Insights

CX Insights turns a retail transaction history and a customer-satisfaction survey into NPS, CSAT, comment themes, and a churn score, then shows those measures on five dashboards.

The retail history follows the column layout of the UCI Online Retail II dataset. That dataset is not in this repository. The rows used here are a synthetic fixture. The survey is a synthetic Qualtrics-style export. Theme labels on the fixture were written by hand. Churn probabilities come from a model trained on a separate synthetic panel, scored onto the fixture as of 1 June 2010.

## Dashboards

| Dashboard | What it shows |
| --- | --- |
| NPS Overview | Response count, NPS, and the promoter / passive / detractor mix |
| CSAT Analysis | Mean CSAT and responses by touchpoint |
| Drivers | Mean scores for delivery, quality, value, support, and website |
| Themes | Classified comment theme and review status |
| Churn Risk | Score per customer for the selected model |

Every dashboard shares five filters: Country, Touchpoint, Time, Theme, and Customer Segment. Churn Risk also has a model switch. The default model is logistic regression.

Open them in a browser:

```text
python -m bi
```

Then go to `http://127.0.0.1:8765`.

The Tableau workbook `tableau/CX Insights.twb` reads `marts.mart_bi_survey` and `marts.mart_bi_churn` on `localhost:5435`, database `cx_insights`, user `cx`. Tableau Desktop was not installed in the environment that built this project, so that file has not been opened there.

On the loaded fixture the unfiltered survey is 4 responses, NPS −25, and mean CSAT 3.75.

## Run the warehouse

```text
docker compose up -d
pip install -r requirements.txt
python -m pipeline run --transactions data/reference/transactions_fixture.csv --survey data/inbox/customer_satisfaction_survey.csv --manifest data/inbox/customer_satisfaction_survey_manifest.csv --classifications data/inbox/comment_classification.csv --churn-scores data/inbox/churn_score.csv
```

PostgreSQL listens on port 5435. Loading the same files again records `skipped_duplicate` and inserts nothing.

Checks:

```text
python -m unittest discover -s tests -v
```

## Portfolio notes

| Document | Contents |
| --- | --- |
| [docs/architecture.md](docs/architecture.md) | Layers from files to dashboards |
| [docs/metrics.md](docs/metrics.md) | Response counts, theme scores, model scores, data-quality results, load counts |
| [docs/demo-script.md](docs/demo-script.md) | Click path for the five dashboards |
| [docs/interview-guide.md](docs/interview-guide.md) | Questions a reviewer is likely to ask |
| [docs/portfolio-summary.md](docs/portfolio-summary.md) | One-page project summary |
| [docs/linkedin-post.md](docs/linkedin-post.md) | Short post |
| [docs/resume-bullets.md](docs/resume-bullets.md) | Resume lines |
| [showcase](showcase) | Recruiter case-study site. Run `npm install` and `npm run dev` in that folder. |

Phase notes live in `docs/data-sources.md`, `docs/warehouse.md`, `docs/data-quality.md`, `ml/themes/eval.md`, and `ml/churn/model_card.md`.
