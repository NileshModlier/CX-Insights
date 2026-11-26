"""Checks for header preservation, score ranges, survey dates, and leakage."""

from __future__ import annotations

import csv
import random
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from generator.behavior import (
    DIMENSIONS,
    Features,
    build_snapshot,
    compose_response,
    response_seed,
    sentiment_from_nps,
    theme_from_scores,
    to_five,
    to_nps,
)
from generator.comments import TEMPLATES, THEMES, assert_template_bank
from generator.generate import GenerationError, generate
from generator.spec import FIXTURE_PATH, ROOT, header_rows, load_survey_spec, resolve_transactions_path
from generator.transactions import Line, TransactionFileError, build_invoices, load_lines
from generator.validate import read_survey, validate_files


QUESTION_NAMES = (
    "NPS",
    "CSAT",
    "Delivery Rating",
    "Product Quality",
    "Value For Money",
    "Support Quality",
    "Website Experience",
    "Touchpoint",
    "Free Text Comment",
)


def _write_csv(path: Path, rows: list[list[str]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerows(rows)


class SurveyContractTests(unittest.TestCase):
    def test_question_order_and_ranges(self) -> None:
        spec = load_survey_spec()
        self.assertEqual(spec["survey_name"], "Customer Satisfaction Survey")
        questions = spec["questions"]
        self.assertEqual(tuple(item["name"] for item in questions), QUESTION_NAMES)
        self.assertEqual((questions[0]["minimum"], questions[0]["maximum"]), (0, 10))
        for question in questions[1:7]:
            self.assertEqual((question["minimum"], question["maximum"]), (1, 5))
        self.assertEqual(
            questions[7]["choices"],
            [
                "Post-purchase email",
                "Delivery",
                "Website",
                "Customer support",
                "Product unpacking",
            ],
        )

    def test_three_header_rows_keep_import_ids(self) -> None:
        rows = header_rows()
        self.assertEqual(len(rows), 3)
        self.assertEqual(len(rows[0]), len(rows[1]))
        self.assertEqual(len(rows[0]), len(rows[2]))
        self.assertEqual(rows[0][0], "StartDate")
        self.assertEqual(rows[1][0], "Start Date")
        self.assertEqual(rows[2][0], '{"ImportId":"startDate"}')
        q1 = rows[0].index("Q1")
        self.assertIn("recommend", rows[1][q1])
        self.assertEqual(rows[2][q1], '{"ImportId":"QID1"}')

    def test_template_bank_is_seeded_by_theme_and_sentiment(self) -> None:
        assert_template_bank()
        self.assertEqual(set(TEMPLATES), set(THEMES))

    def test_score_helpers_stay_inside_legal_ranges(self) -> None:
        self.assertEqual(to_nps(-1), 0)
        self.assertEqual(to_nps(0), 0)
        self.assertEqual(to_nps(1), 10)
        self.assertEqual(to_nps(2), 10)
        self.assertEqual(to_five(-0.2), 1)
        self.assertEqual(to_five(0), 1)
        self.assertEqual(to_five(1), 5)
        self.assertEqual(sentiment_from_nps(0), "negative")
        self.assertEqual(sentiment_from_nps(6), "negative")
        self.assertEqual(sentiment_from_nps(7), "neutral")
        self.assertEqual(sentiment_from_nps(8), "neutral")
        self.assertEqual(sentiment_from_nps(9), "positive")
        self.assertEqual(sentiment_from_nps(10), "positive")
        perfect = {name: 5 for name in DIMENSIONS}
        self.assertEqual(theme_from_scores(9, perfect), "loyalty")
        self.assertEqual(theme_from_scores(8, perfect), "loyalty")
        weaker_delivery = dict(perfect)
        weaker_delivery["delivery"] = 3
        self.assertEqual(theme_from_scores(8, weaker_delivery), "delivery")

    def test_extreme_histories_cannot_leave_the_scales(self) -> None:
        histories = [
            Features(1, 0.0, False, 10.0, 10.0),
            Features(1, 1.0, True, -50.0, 1000.0),
            Features(12, 0.5, True, 5000.0, 400.0),
            Features(0, 3.0, True, 0.0, 0.0),
        ]
        for features in histories:
            for seed in range(40):
                answers = compose_response(features, random.Random(seed))
                self.assertGreaterEqual(answers.nps, 0)
                self.assertLessEqual(answers.nps, 10)
                for score in answers.as_dict().values():
                    self.assertGreaterEqual(score, 1)
                    self.assertLessEqual(score, 5)
                self.assertIn(answers.touchpoint, load_survey_spec()["questions"][7]["choices"])
                if answers.comment:
                    self.assertIn(answers.comment, TEMPLATES[answers.theme][answers.sentiment])


class TransactionSourceTests(unittest.TestCase):
    def test_fixture_uses_online_retail_ii_columns(self) -> None:
        lines = load_lines(FIXTURE_PATH)
        self.assertEqual(len(lines), 14)
        self.assertTrue(any(line.customer_id is None for line in lines))
        self.assertTrue(any(line.description == "GIFT BOX, SMALL" for line in lines))
        invoices = build_invoices(lines)
        self.assertEqual(
            next(invoice.timestamp for invoice in invoices if invoice.invoice == "100001"),
            datetime(2010, 6, 1, 9, 15),
        )

    def test_online_retail_i_columns_are_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "retail_i.csv"
            _write_csv(
                path,
                [
                    ["InvoiceNo", "StockCode", "Description", "Quantity", "InvoiceDate", "UnitPrice", "CustomerID", "Country"],
                    ["536365", "85123A", "HEART", "6", "2010-12-01 08:26:00", "2.55", "17850", "United Kingdom"],
                ],
            )
            with self.assertRaises(TransactionFileError):
                load_lines(path)

    def test_inbox_workbook_wins_over_the_fixture(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            inbox = Path(tmp)
            workbook = inbox / "online_retail_II.xlsx"
            workbook.write_bytes(b"")
            chosen = resolve_transactions_path(inbox=inbox, fixture=FIXTURE_PATH)
            self.assertEqual(chosen, workbook)

    def test_xlsx_reads_every_sheet(self) -> None:
        try:
            import openpyxl
        except ImportError:
            self.skipTest("openpyxl is not installed")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "online_retail_II.xlsx"
            workbook = openpyxl.Workbook()
            first = workbook.active
            first.title = "Year 2009-2010"
            second = workbook.create_sheet("Year 2010-2011")
            header = ["Invoice", "StockCode", "Description", "Quantity", "InvoiceDate", "Price", "Customer ID", "Country"]
            first.append(header)
            second.append(header)
            first.append(["100001", "MUG-1", "CERAMIC MUG", 12, datetime(2010, 6, 1, 9, 15), 6.95, 90001, "United Kingdom"])
            second.append(["100099", "MUG-1", "CERAMIC MUG", -12, datetime(2010, 7, 15, 10, 0), 6.95, 90001, "United Kingdom"])
            workbook.save(path)
            workbook.close()
            lines = load_lines(path)
            self.assertEqual({line.invoice for line in lines}, {"100001", "100099"})
            invoices = build_invoices(lines)
            focal = next(invoice for invoice in invoices if invoice.invoice == "100001")
            snapshot = build_snapshot(invoices, datetime(2010, 6, 6, 9, 0), focal)
            self.assertEqual(snapshot.invoices_in_snapshot, ("100001",))
            self.assertEqual(snapshot.future_invoices, ("100099",))


class GenerationTests(unittest.TestCase):
    def _generate(self, directory: Path, **kwargs):
        return generate(
            transactions_path=kwargs.pop("transactions_path", FIXTURE_PATH),
            survey_path=directory / "customer_satisfaction_survey.csv",
            seed=kwargs.pop("seed", 42),
            now=kwargs.pop("now", datetime(2026, 11, 25, 12, 0)),
            **kwargs,
        )

    def test_headers_scores_dates_and_excluded_future_return(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            result = self._generate(Path(tmp))
            errors = validate_files(
                result.survey_path,
                result.manifest_path,
                FIXTURE_PATH,
                result.about_path,
                now=datetime(2026, 11, 25, 12, 0),
            )
            self.assertEqual(errors, [])

            header, rows = read_survey(result.survey_path)
            self.assertEqual(header, header_rows())
            self.assertEqual(header[0][0], "StartDate")
            self.assertNotEqual(header[1][0], "StartDate")

            customers = {row["CustomerID"] for row in rows}
            self.assertEqual(customers, {"90001", "90002", "90003", "90004"})
            self.assertNotIn("90005", customers)

            leaked = next(row for row in rows if row["CustomerID"] == "90001")
            response = next(item for item in result.responses if item.customer_id == "90001")
            self.assertEqual(leaked["Invoice"], "100001")
            self.assertEqual(response.future_invoices, ("100099",))
            self.assertNotIn("100099", response.invoices_in_snapshot)
            self.assertEqual(response.return_pressure, 0)
            self.assertFalse(response.has_credit)
            self.assertEqual(response.n_orders, 1)
            self.assertGreaterEqual(response.answers.delivery, 4)
            self.assertLess(response.timing.start, datetime(2010, 7, 15, 10, 0))
            self.assertLess(response.invoice.timestamp, response.timing.start)
            self.assertLessEqual(response.timing.start, response.timing.end)
            self.assertLessEqual(response.timing.end, response.timing.recorded)
            self.assertLessEqual(response.timing.recorded, datetime(2010, 12, 1, 10, 0))
            self.assertEqual(leaked["DataClass"], "synthetic")
            self.assertEqual(leaked["ExternalReference"], "90001")
            self.assertEqual(leaked["RecipientEmail"], "")

            history = build_invoices(load_lines(FIXTURE_PATH))
            customer_history = [invoice for invoice in history if invoice.customer_id == "90001"]
            return_invoice = next(invoice for invoice in customer_history if invoice.invoice == "100099")
            dirty = build_snapshot(customer_history, return_invoice.timestamp, response.invoice)
            dirty_answers = compose_response(
                dirty.features,
                random.Random(response_seed(42, "90001", "100001")),
            )
            self.assertLess(dirty_answers.delivery, response.answers.delivery)
            self.assertGreater(dirty.features.return_pressure, 0)

            for row in rows:
                nps = int(row["Q1"])
                self.assertGreaterEqual(nps, 0)
                self.assertLessEqual(nps, 10)
                for field in ("Q2", "Q3", "Q4", "Q5", "Q6", "Q7"):
                    score = int(row[field])
                    self.assertGreaterEqual(score, 1)
                    self.assertLessEqual(score, 5)
                order_date = datetime.strptime(row["OrderDate"], "%Y-%m-%d %H:%M:%S")
                start = datetime.strptime(row["StartDate"], "%Y-%m-%d %H:%M:%S")
                end = datetime.strptime(row["EndDate"], "%Y-%m-%d %H:%M:%S")
                recorded = datetime.strptime(row["RecordedDate"], "%Y-%m-%d %H:%M:%S")
                self.assertLess(order_date, start)
                self.assertLessEqual(start, end)
                self.assertLessEqual(end, recorded)
                self.assertLessEqual(recorded, datetime(2026, 11, 25, 12, 0))

    def test_same_seed_rewrites_the_same_bytes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            first = self._generate(Path(tmp) / "a")
            second = self._generate(Path(tmp) / "b")
            self.assertEqual(first.survey_path.read_bytes(), second.survey_path.read_bytes())
            self.assertEqual(first.manifest_path.read_bytes(), second.manifest_path.read_bytes())
            self.assertEqual(first.about_path.read_bytes(), second.about_path.read_bytes())

    def test_checked_in_sample_matches_the_generator(self) -> None:
        inbox = ROOT / "data" / "inbox"
        with tempfile.TemporaryDirectory() as tmp:
            fresh = self._generate(Path(tmp))
            self.assertEqual(
                (inbox / "customer_satisfaction_survey.csv").read_bytes(),
                fresh.survey_path.read_bytes(),
            )
            self.assertEqual(
                (inbox / "customer_satisfaction_survey_manifest.csv").read_bytes(),
                fresh.manifest_path.read_bytes(),
            )
            self.assertEqual(
                (inbox / "customer_satisfaction_survey_about.json").read_bytes(),
                fresh.about_path.read_bytes(),
            )

    def test_as_of_drops_orders_that_cannot_be_surveyed_yet(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            result = self._generate(Path(tmp), as_of=datetime(2010, 6, 30, 23, 59, 59))
            self.assertEqual({item.customer_id for item in result.responses}, {"90001", "90002"})
            for item in result.responses:
                self.assertLessEqual(item.timing.recorded, datetime(2010, 6, 30, 23, 59, 59))
                self.assertLess(item.invoice.timestamp, item.timing.start)

    def test_as_of_in_the_future_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(GenerationError):
                self._generate(Path(tmp), as_of=datetime(2999, 1, 1))

    def test_transaction_after_the_clock_cannot_change_the_june_snapshot(self) -> None:
        extra = Line(
            invoice="100500",
            stock_code="MUG-1",
            description="CERAMIC MUG",
            quantity=-12,
            invoice_date=datetime(2030, 1, 1, 9, 0),
            price=6.95,
            customer_id="90001",
            country="United Kingdom",
            source_row=99,
        )
        invoices = build_invoices(load_lines(FIXTURE_PATH) + [extra])
        with tempfile.TemporaryDirectory() as tmp:
            result = self._generate(Path(tmp))
        response = next(item for item in result.responses if item.customer_id == "90001")
        history = [invoice for invoice in invoices if invoice.customer_id == "90001"]
        snapshot = build_snapshot(history, response.timing.start, response.invoice)
        self.assertNotIn("100500", snapshot.invoices_in_snapshot)
        self.assertIn("100500", snapshot.future_invoices)

    def test_broken_header_and_illegal_score_fail_validation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            result = self._generate(Path(tmp))
            broken = Path(tmp) / "broken.csv"
            text = result.survey_path.read_text(encoding="utf-8-sig")
            broken.write_text(text.replace("StartDate", "Started", 1), encoding="utf-8-sig")
            errors = validate_files(broken, result.manifest_path, FIXTURE_PATH, result.about_path)
            self.assertTrue(any("header" in error.lower() for error in errors))

            with result.survey_path.open(encoding="utf-8-sig", newline="") as handle:
                rows = list(csv.reader(handle))
            q1 = rows[0].index("Q1")
            rows[3][q1] = "11"
            illegal = Path(tmp) / "illegal.csv"
            _write_csv(illegal, rows)
            errors = validate_files(illegal, result.manifest_path, FIXTURE_PATH, result.about_path)
            self.assertTrue(any("NPS" in error and "11" in error for error in errors))

            with result.manifest_path.open(encoding="utf-8", newline="") as handle:
                manifest = list(csv.DictReader(handle))
            leaked = next(row for row in manifest if row["customer_id"] == "90001")
            leaked["invoices_in_snapshot"] = leaked["invoices_in_snapshot"] + "|100099"
            leaked["future_invoices_excluded"] = ""
            leaked_path = Path(tmp) / "leaked_manifest.csv"
            with leaked_path.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=manifest[0].keys(), lineterminator="\n")
                writer.writeheader()
                writer.writerows(manifest)
            errors = validate_files(result.survey_path, leaked_path, FIXTURE_PATH, result.about_path)
            self.assertTrue(any("future" in error or "snapshot" in error for error in errors))


if __name__ == "__main__":
    unittest.main()
