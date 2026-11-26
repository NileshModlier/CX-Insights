# Model Card

**Part A: churn propensity models. Part B: comment theme classifier.**

> **Evidence boundary.** Part A describes models trained and evaluated on a **synthetic** 640-customer panel. They were re-run and reproduced on 25 November 2026. Part B describes a classifier whose code is unit-tested with fake clients, but which **has never been run against a language model**. Neither model has scored a real customer or a real comment. The structure follows Mitchell et al., *Model Cards for Model Reporting* (2019).

---

## Part A: Churn propensity

### A1. Model details

| Field | Value |
| --- | --- |
| Name | CX Insights churn models |
| Version | Unversioned. Refit from seed 42 on every run (no stored artefact) |
| Date | Metrics recorded in `ml/churn/metrics.json`. Reproduced 25 November 2026 |
| Type | Binary classification: no purchase in the next 90 days |
| Models | Recency rule `r/(r+45)` · Logistic regression (L2, `max_iter=1000`) on standardised features · Gradient boosting (80 trees, depth 2, learning rate 0.08) |
| Primary | Logistic regression, by highest test PR-AUC |
| Libraries | numpy 2.4.6, scikit-learn 1.7.2 |
| Code | `ml/churn/` (contract, panel, features, models, metrics, run) |
| Owner | Nilesh P Raghavan (portfolio) |

### A2. Intended use

| | |
| --- | --- |
| Primary use | Rank existing customers for retention outreach, alongside their survey context |
| Users | Retention or CRM analysts |
| Out of scope | Refusing service, pricing, credit, or any automated decision about an individual. Predicting *why* a customer leaves. Customers with no purchase history |

### A3. Factors

| Factor | Relevance |
| --- | --- |
| Survey coverage | 95% of training and 97.5% of test customers have at least one survey by the score date (computed for this documentation). Real survey response rates are usually far lower, so missing-NPS handling matters more in practice |
| Country | Not a feature. Not evaluated by country (the panel has no country) |
| Tenure | Implicit in recency and frequency. Not evaluated by segment |
| Seasonality | Train and test cutoffs are June and December. The test window (January–March) follows peak gift season |

### A4. Metrics

| Metric | Why |
| --- | --- |
| PR-AUC (average precision) | Ranking quality for the positive class. Selection criterion |
| ROC-AUC | Threshold-free ranking |
| Expected calibration error (10 equal-width bins) | Whether a 0.3 means 30% |
| Top-decile lift | What outreach to the top 10% gains over random |

### A5. Evaluation data

Same panel, test score date 2010-12-31 23:59:59, 640 customers, churn rate 0.430. Labels come from purchases in the following 90 days. The training label window closes on 2010-09-28, before the test date.

### A6. Training data

Same panel, score date 2010-06-30 23:59:59, 640 customers, churn rate 0.308. NPS and CSAT medians (8, 4) and the recency scale (45) are fit on these rows only.

### A7. Quantitative analysis

| Model | ROC-AUC | PR-AUC | ECE | Lift@10% |
| --- | ---: | ---: | ---: | ---: |
| Recency rule | 0.811 | 0.833 | 0.162 | 2.327 |
| Logistic regression | 0.810 | 0.834 | 0.067 | 2.327 |
| Gradient boosting | 0.801 | 0.819 | 0.057 | 2.327 |

Bootstrap 95% interval for LR − recency PR-AUC: −0.008 to +0.011 (computed for this documentation). The learned models don't rank better than the rule on this panel. Their advantage is calibration. LR under-predicts above 0.4 because churn rose from 0.308 to 0.430 between cutoffs. Full tables are in [CHURN_MODEL.md](CHURN_MODEL.md).

### A8. Ethical considerations

| Concern | Position |
| --- | --- |
| Personal data | None. Synthetic ids only |
| Fairness | No protected attributes are used or available. Country isn't a feature. A real deployment would test score distributions across regions and customer types |
| Feedback loop | Customers contacted because of a high score may buy, which changes future labels. Keep a holdout group to measure outreach effect |
| Survey effect | Detractors could be treated differently because they gave feedback. Use the score to offer help, not to deprioritise |

### A9. Caveats and recommendations

1. The panel encodes recency as the main driver, so the results describe the simulator.
2. Model selection used the test set. Add a validation cutoff.
3. Coefficient signs for `detractor_flag` (−) and `frequency` (+) are counter-intuitive because of collinearity. Don't present them as drivers.
4. Same customers in train and test: out-of-time only.
5. Recalibrate on the latest window before using probabilities as rates.
6. Refit on real Online Retail II data, with warehouse-defined features, before any use.

---

## Part B: Comment theme classifier

### B1. Model details

| Field | Value |
| --- | --- |
| Name | CX Insights theme classifier |
| Type | LLM-based single-label text classification with abstention |
| Model | Configurable. Default `gpt-4o-mini` via an OpenAI-compatible chat API. Any compatible endpoint, including a local Ollama server, can be configured but **hasn't been tested** |
| Inference | Temperature 0. Strict JSON schema. Two prompts per comment. Pydantic validation |
| Labels | delivery, quality, value, support, website, returns, other |
| Decision rule | Accept when both prompts agree and the lower confidence is ≥ 0.6. Otherwise `pending_review` with a reason |
| Code | `ml/themes/` |

### B2. Intended use

| | |
| --- | --- |
| Primary use | Count comment themes for CX reporting, with low-certainty cases routed to a person |
| Out of scope | Sentiment scoring, responding to customers, any decision about an individual customer |

### B3. Evaluation

| Item | Status |
| --- | --- |
| Gold set | 150 hand-labelled comments, 21–22 per theme |
| Harness check | Gold against itself: macro F1 1, agreement 1, kappa 1. This proves the metric code only |
| Live model score | **None stored.** No run on the gold set has been made |
| Coverage, accuracy on accepted, threshold sweep | Not measured |

### B4. Ethical and operational considerations

| Concern | Position |
| --- | --- |
| Personal data in comments | Real comments can contain names, order numbers, and contact details. Redact before a hosted API, or use a local model |
| Over-trust | Confidence is self-reported by the model and uncalibrated. The two-prompt rule and the review queue limit the damage |
| Review loop | Reviewer decisions can't be loaded back today (F2) |
| Blank comments | Labelled `other` with confidence 0 and queued. They inflate `other` on dashboards (F12) |
| Drift | `model_name` is stored per row. Re-evaluate on every model change |

### B5. Caveats

1. No accuracy can be claimed until a live gold-set run is stored.
2. Agreement and kappa in `evaluate` exclude abstentions. Report coverage beside them.
3. The four fixture labels are hand-written. Their prompt columns were entered by hand.
