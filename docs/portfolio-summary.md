# Portfolio summary

CX Insights is an end-to-end customer-experience warehouse: survey responses, comment themes, and a churn score, shown on five filtered dashboards.

The demo data is a 14-line retail fixture and 4 survey responses. Transactions use the Online Retail II column layout. The UCI file itself is not in the repo. Surveys are generated only from invoices that have already happened. Countries on the dashboard come from a slowly changing customer dimension, so a later country change does not rewrite an earlier response.

Comment themes are one of delivery, quality, value, support, website, returns, or other. Two prompts must agree. Confidence below 0.6, a schema failure, or a disagreement goes to a review queue. The 150-comment gold set scores perfectly against itself. A live model accuracy is not published.

Churn uses recency, frequency, monetary value, cancellation rate, latest NPS, latest CSAT, a detractor flag, and the count of negative themes, all as of the score date. A recency rule, a logistic regression, and a gradient boosting model are scored on a later window of 640 customers. Logistic regression is the primary model: test PR-AUC 0.834, ROC-AUC 0.810, calibration error 0.067, top-decile lift 2.33. The fixture keeps every model's score. Logistic regression and gradient boosting rank the two scored customers in opposite orders.

Data-quality checks are part of the build. The loaded fixture passes 279 tests, warns once, and errors never. The warning is three return quantities. Loading the same files a second time inserts nothing.

The dashboards are NPS Overview, CSAT Analysis, Drivers, Themes, and Churn Risk. Filters are country, touchpoint, time, theme, and customer segment. Unfiltered, the fixture reads 4 responses, NPS −25, mean CSAT 3.75. Filtering to Passive customers moves NPS to 0. `python -m bi` serves that experience on `http://127.0.0.1:8765`. A Tableau workbook points at the same marts.
