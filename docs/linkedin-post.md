# LinkedIn post

I finished CX Insights, a small customer-experience warehouse with five dashboards: NPS, CSAT, rating drivers, comment themes, and churn risk.

The survey is generated from invoices that have already happened, and the churn features stop at the score date. On the demo fixture that rule is visible: the customer scored on 1 June does not pick up the survey from 13 June or the return from 15 July.

Themes go through two prompts and a review queue. I published the gold-set harness result (macro F1, agreement, and kappa of 1 when the labels are scored against themselves) and left live model accuracy unpublished, because that run is not stored.

The churn test window is later than the training labels. Logistic regression leads on PR-AUC at 0.834. Gradient boosting is slightly better calibrated. The dashboard shows both, because on the fixture they disagree about which customer is riskier.

Data quality is in the build: 279 passes, one warning for three genuine returns, and a second load of the same files inserts nothing.

The walkthrough is `python -m bi` against the warehouse marts. The Tableau workbook reads those same marts.
