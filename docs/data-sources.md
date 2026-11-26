# Data sources

CX Insights phase M1 defines the real transaction file, the synthetic customer-satisfaction survey, and the rules used to generate that survey. The warehouse built on these files is documented in `docs/warehouse.md`. M1 does not build a Tableau workbook or a machine-learning model.

## Real data: Online Retail II

The transaction source is Online Retail II, a real extract from a UK-based non-store online retailer that sells all-occasion giftware. Many of its customers are wholesalers. The file contains invoice lines from 1 December 2009 through 9 December 2011.

| | |
| --- | --- |
| Source | [UCI Machine Learning Repository, dataset 502](https://archive.ics.uci.edu/dataset/502/online+retail+ii) |
| DOI | [10.24432/C5CG6D](https://doi.org/10.24432/C5CG6D) |
| Creator | Daqing Chen, Public Analytics group, London South Bank University. Donated to UCI on 20 September 2019. |
| File | `online_retail_II.xlsx` (about 43.5 MB, 1,067,371 lines) |
| Sheets | `Year 2009-2010` and `Year 2010-2011` |
| License | [Creative Commons Attribution 4.0 International (CC BY 4.0)](https://creativecommons.org/licenses/by/4.0/) |

Citation:

> Chen, D. (2012). Online Retail II [Dataset]. UCI Machine Learning Repository. https://doi.org/10.24432/C5CG6D

Attribution:

> "Online Retail II" by Daqing Chen, UCI Machine Learning Repository, licensed under CC BY 4.0.

This repository does not redistribute the workbook. Download it from UCI and save it as `data/inbox/online_retail_II.xlsx`. The same notice is stored beside the schema in `data/reference/ONLINE_RETAIL_II_ATTRIBUTION.txt`. The project does not modify the workbook. A separate synthetic survey file is written from it.

The loader expects the Online Retail II column names. Online Retail I, which uses `InvoiceNo` and `UnitPrice`, is a different dataset and is rejected.

| UCI column | Meaning |
| --- | --- |
| Invoice | Invoice identifier. A leading `C` is a cancellation. Keep it as text. |
| StockCode | Product code. Keep it as text; some codes contain letters. |
| Description | Product description. Missing on some rows. |
| Quantity | Units on the line. Negative values are returns or cancellations. |
| InvoiceDate | Civil timestamp with no timezone, from `2009-12-01 07:45:00` through `2011-12-09 12:50:00`. |
| Price | Unit price. The source contains zeros and a small number of negative prices. |
| Customer ID | Customer identifier. Blank on guest checkout lines. Often stored as a number in Excel. |
| Country | Delivery country recorded by the retailer. |

Known properties that the generator has to respect:

- Guest lines have no customer id, so they cannot be tied to a survey respondent.
- Cancellations are separate invoices. They are not survey focals. When they occur before a survey opens, they count as credit.
- One invoice can have many lines, and those lines share a timestamp in the published file. The loader still treats the invoice time as the latest line time, so a late line cannot hide inside an earlier one.
- Customer id `12346` and similar values arrive from Excel as `12346.0`. They are stored as `12346`.

The column dictionary is `data/reference/online_retail_ii_schema.csv`.

## Synthetic data: Customer Satisfaction Survey

Online Retail II has no survey responses. The generator writes a Qualtrics-compatible export of a Customer Satisfaction Survey, one completed response per eligible customer, about that customer's latest sales invoice that can still be completed before the simulation clock.

The survey contract is `data/reference/customer_satisfaction_survey.json`.

Qualtrics CSV exports keep three header rows. Row 1 is the field id (`StartDate`, `Q1`). Row 2 is the label or the question text. Row 3 is the ImportId metadata (`{"ImportId":"QID1"}`). Response data starts on row 4. All three header rows are required to re-import the file. The generator writes them from the contract, and the checker rejects a file whose headers differ. The export is UTF-8 with a byte order mark, which is the encoding Excel and Qualtrics both accept.

Questions, in order:

| Field | Name | Scale |
| --- | --- | --- |
| Q1 | NPS | Integer 0–10. 0 is not at all likely, 10 is extremely likely. |
| Q2 | CSAT | Integer 1–5. 1 is very dissatisfied, 5 is very satisfied. |
| Q3 | Delivery Rating | Integer 1–5. |
| Q4 | Product Quality | Integer 1–5. |
| Q5 | Value For Money | Integer 1–5. |
| Q6 | Support Quality | Integer 1–5. |
| Q7 | Website Experience | Integer 1–5. |
| Q8 | Touchpoint | One of: Post-purchase email, Delivery, Website, Customer support, Product unpacking. |
| Q9 | Free Text Comment | Open text, or blank when the respondent leaves it empty. |

Scores are Qualtrics recode values, not choice labels.

Embedded fields, which a post-purchase distribution would already know:

| Field | Value |
| --- | --- |
| CustomerID | Transaction customer id. Also copied to External Data Reference. |
| Invoice | Focal sales invoice. |
| OrderDate | Timestamp of that invoice. |
| DataClass | Always `synthetic`. |

`Status` is `0`, the Qualtrics numeric code for a normal response. Qualtrics status `256` means their own synthetic-panel product, which this file is not. `DataClass` is the marker that these rows were generated here. Names, email addresses, IP addresses, and coordinates are left blank. The generator does not invent personal data.

The file beside the survey, `customer_satisfaction_survey_manifest.csv`, is the generation record. It stores the feature cutoff, the invoices that were visible, the invoices that were excluded, the seeded theme, and the seeded sentiment. It is not a warehouse table. `customer_satisfaction_survey_about.json` records the seed, the source file, and the simulation clock.

### Themes and comments

Comments come from a fixed bank in `generator/comments.py`, not from a language model. The theme and the sentiment are chosen first, and the sentence is drawn from that cell of the bank.

- Sentiment follows the NPS bands: 0–6 negative, 7–8 neutral, 9–10 positive.
- The theme is the dimension with the strictly lowest rating. If several share that low score, the order is delivery, then product quality, then value for money, then support, then website.
- When no dimension is strictly lower, the theme is loyalty. The same is true when NPS is 9 or 10 and every rating is 4 or 5.
- The touchpoint follows the theme: Delivery, Product unpacking, Website, Customer support, or Post-purchase email when the theme is loyalty. Value for money also maps to Website.
- Negative responses include a comment more often than neutral ones. A blank comment is a non-response. The theme and sentiment are still recorded in the manifest.

Repeating sentences are expected. The bank is the ground truth for the seed.

## Generation assumptions

1. The simulation clock defaults to the latest invoice timestamp in the input file, and it is never later than the time the generator is run. `--as-of` can set an earlier clock. It cannot set a future one.
2. Each customer with an id receives at most one survey, about their latest sales invoice for which a response can be recorded on or before the clock. Guest checkout lines are not surveyed. Cancellation invoices are not focals.
3. The survey opens 2–12 days after the invoice, plus 1–6 hours and 0, 15, 30, or 45 minutes. Completion takes 45–600 seconds. The recorded time is 5–90 seconds after submission. A draw that would finish after the clock is retried, then the customer is skipped.
4. A transaction is visible to a response only when its invoice timestamp is less than or equal to the survey start. The survey start is strictly later than the focal invoice. Returns and cancellations that happen after the survey opens are ignored, even when they are already in the file.
5. Scores are a fixed function of the visible history plus a jitter of at most 0.02 on the unit interval. Repeat purchasing lifts the base index. Visible cancellations and negative quantities lower delivery, product quality, and support. A focal order above 250 in gross merchandise value lowers value for money. Country is not an input. This is a scenario rule for synthetic answers. It is not an estimate of real customer opinion and it is not a trained model.
6. NPS and CSAT are the integer images of the average of the five experience indexes. NPS uses half-up rounding of `index × 10` onto 0–10. The five ratings use half-up rounding of `1 + index × 4` onto 1–5.
7. The answer stream for a response is seeded only by the master seed, the customer id, and the focal invoice. A later invoice cannot change the random draws of an earlier response. Timing draws use a separate stream.
8. The same seed and the same input file reproduce the same bytes. The run record does not include a wall-clock "generated at" time.
9. `data/reference/transactions_fixture.csv` is invented. It uses the Online Retail II column layout so the generator can run before the workbook is downloaded. It is not Online Retail II and must not be cited as Chen (2012).

## Checks

The generator runs these checks before it writes a file. They can also be run on a file that is already written.

- Header preservation. The three Qualtrics header rows match the survey contract, and the reader does not promote row 2 into the column names.
- Score ranges. NPS is an integer from 0 through 10. CSAT and the five ratings are integers from 1 through 5. Touchpoint is one of the five choices.
- Survey dates. Every timestamp parses. The order is invoice, then start, then end, then recorded. The lag, duration, and record delay sit inside the windows above. Nothing is dated after the simulation clock or after the current time.
- No future leakage. For each response the checker rebuilds the snapshot from the raw transactions at the survey start, checks that later invoices are absent, and replays the scores, theme, sentiment, and comment from that snapshot and the response seed. A manifest that claims a future invoice was visible fails this check.

Run them from the project root:

```text
python -m unittest discover -s tests -v
python -m generator --validate
```

Generate the checked-in fixture sample:

```text
python -m generator --transactions data/reference/transactions_fixture.csv --seed 42
```

That writes:

- `data/inbox/customer_satisfaction_survey.csv`
- `data/inbox/customer_satisfaction_survey_manifest.csv`
- `data/inbox/customer_satisfaction_survey_about.json`

Generate from the UCI workbook once it is in the inbox. Reading the workbook needs `openpyxl` (`pip install -r requirements.txt`). The CSV fixture does not.

```text
python -m generator --transactions data/inbox/online_retail_II.xlsx --seed 42 --output data/inbox/customer_satisfaction_survey.csv
```

If `--transactions` is omitted and `data/inbox/online_retail_II.xlsx` is present, that workbook is the source. Otherwise the generator uses the fixture and says so in the run summary.
