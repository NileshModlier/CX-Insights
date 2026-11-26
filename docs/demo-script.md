# Demo script

Time: about eight minutes. Have PostgreSQL running and the fixture already loaded (`python -m pipeline run` with the five inbox paths in the README). Then:

```text
python -m bi
```

Open `http://127.0.0.1:8765`.

If Tableau Desktop is installed, the same marts are in `tableau/CX Insights.twb` on `localhost` port `5435`, database `cx_insights`, user `cx`, password `cx`. This script uses the browser, which is the view that was exercised here.

## 1. NPS Overview (1 minute)

Leave every filter on All.

Say: four survey responses. NPS is −25 because one of the four is a detractor and none is a promoter. Mean CSAT is 3.75. Three customers are Passive and one is a Detractor.

Point at the months: May, June, October, and November 2010. Each month is a single response.

## 2. A filter that changes the score (1 minute)

Set Customer Segment to Passive.

Say: the detractor drops out. Three responses remain, all NPS 8, so NPS moves from −25 to 0 and CSAT moves from 3.75 to 4.00. The same five filters apply on every tab.

Set the segment back to All. Set Country to Germany.

Say: Germany is one response, customer 90004, NPS 8, so NPS is 0. Then set Theme to delivery. Germany has no delivery comment, so the page says there are no rows. Clear both filters.

## 3. CSAT and drivers (1 minute)

Open CSAT Analysis. Mean CSAT is 3.75. Three responses are Post-purchase email and one is Delivery.

Open Drivers. Value and website average 4.00. Delivery, quality, and support average 3.75. The gap is the French delivery response: those three drivers are 3, and value and website are 4.

Set Touchpoint to Delivery to show that one response: CSAT 3, delivery 3, quality 3, support 3. Clear the filter.

## 4. Themes (1 minute)

Open Themes. Three comments are `other` and one is `delivery`. Two are accepted and two are pending review.

Say: the pending rows are blank comments. They were not sent to a model. They sit on the review queue as `other` with confidence 0. The delivery comment, about a late and crushed parcel, was accepted. The gold set used to check the scorer has 150 hand labels. Scoring that file against itself returns macro F1, agreement, and kappa of 1. A live model accuracy is not published, because that run has not been stored.

## 5. Churn risk (2 minutes)

Open Churn Risk. The model is logistic regression.

| Customer | Probability | Why |
| --- | --- | --- |
| 90001, United Kingdom | 18.0% | Bought the same day as the score. No survey exists yet, so the segment is Unscored and the theme is unknown. |
| 90002, France | 13.7% | Last purchase 12 days earlier, one cancellation, NPS 6, one negative theme. |

Say: 90001's June survey and July return are after the 1 June score date, so they are not features. Monetary value on that score is 133.80, the June purchase only.

Switch Model to gradient_boosting. 90001 falls to 9.9% and 90002 rises to 29.6%. The models disagree, and the fact table keeps both.

Set Country to Germany. There is no score for 90004, so the table is empty and the mean is blank. Clear the country.

## 6. Close (1 minute)

Say: the test set is 640 customers scored on 31 December 2010, after the training labels have closed. Logistic regression is the default because its test PR-AUC is 0.834, ahead of the recency rule at 0.833 and gradient boosting at 0.819. Top-decile lift is 2.33 for all three. The data-quality build is 279 passes, 1 warning, 0 errors. The warning is three return quantities, which are expected. Loading the same files again does not insert them a second time.
