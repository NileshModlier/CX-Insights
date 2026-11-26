"""Temporal churn features, leakage, and published metrics."""

from __future__ import annotations

import csv
import json
import unittest
from datetime import datetime, timedelta
from decimal import Decimal

from ml.churn.contract import (
    FIXTURE_AS_OF,
    HORIZON_DAYS,
    MODEL_NAMES,
    TEST_AS_OF,
    TRAIN_AS_OF,
    label_window_end,
)
from ml.churn.features import LineEvent, SurveyEvent, build_dataset, customer_features
from ml.churn.panel import generate_panel
from ml.churn.run import METRICS_PATH, SCORE_PATH, fixture_events, run_experiment, score_fixture


def _purchase(when: datetime, invoice: str = "A", quantity: int = 2) -> LineEvent:
    return LineEvent(
        customer_id="1",
        invoice=invoice,
        invoice_date=when,
        quantity=quantity,
        unit_price=Decimal("10.00"),
        is_cancellation=False,
    )


class LeakageTests(unittest.TestCase):
    def test_events_after_the_cutoff_do_not_change_features(self) -> None:
        as_of = datetime(2010, 6, 1, 23, 59, 59)
        history = [_purchase(datetime(2010, 5, 1))]
        future_purchase = _purchase(datetime(2010, 7, 1), invoice="LATER")
        future_survey = [
            SurveyEvent(
                customer_id="1",
                survey_at=datetime(2010, 6, 13, 10, 15),
                nps=0,
                csat=1,
                sentiment="negative",
            )
        ]
        before = customer_features("1", history, [], as_of, HORIZON_DAYS)
        after = customer_features("1", history + [future_purchase], future_survey, as_of, HORIZON_DAYS)
        self.assertIsNotNone(before)
        self.assertIsNotNone(after)
        assert before is not None and after is not None
        self.assertEqual(before.recency_days, after.recency_days)
        self.assertEqual(before.frequency, after.frequency)
        self.assertEqual(before.monetary_value, after.monetary_value)
        self.assertEqual(before.latest_nps, after.latest_nps)
        self.assertEqual(before.negative_theme_count, after.negative_theme_count)
        self.assertEqual(before.churned, 1)
        self.assertEqual(after.churned, 0)

    def test_a_later_cancellation_is_not_a_retained_purchase(self) -> None:
        as_of = datetime(2010, 6, 1, 23, 59, 59)
        lines = [
            _purchase(datetime(2010, 5, 1)),
            LineEvent(
                customer_id="1",
                invoice="CRETURN",
                invoice_date=datetime(2010, 7, 15, 10, 0),
                quantity=-2,
                unit_price=Decimal("10.00"),
                is_cancellation=True,
            ),
        ]
        row = customer_features("1", lines, [], as_of, HORIZON_DAYS)
        assert row is not None
        self.assertEqual(row.monetary_value, Decimal("20.00"))
        self.assertEqual(row.churned, 1)

    def test_fixture_cutoff_hides_the_july_return_and_the_june_survey(self) -> None:
        rows = {row.customer_id: row for row in build_dataset(*fixture_events(), FIXTURE_AS_OF, HORIZON_DAYS)}
        self.assertEqual(set(rows), {"90001", "90002"})
        first = rows["90001"]
        self.assertEqual(first.recency_days, 0)
        self.assertEqual(first.frequency, 1)
        self.assertEqual(first.monetary_value, Decimal("133.80"))
        self.assertEqual(first.cancellation_rate, Decimal("0.000000"))
        self.assertIsNone(first.latest_nps)
        self.assertIsNone(first.latest_csat)
        self.assertEqual(first.detractor_flag, 0)
        self.assertEqual(first.negative_theme_count, 0)
        second = rows["90002"]
        self.assertEqual(second.recency_days, 12)
        self.assertEqual(second.frequency, 2)
        self.assertEqual(second.monetary_value, Decimal("15.00"))
        self.assertEqual(second.cancellation_rate, Decimal("0.333333"))
        self.assertEqual(second.latest_nps, 6)
        self.assertEqual(second.latest_csat, 3)
        self.assertEqual(second.detractor_flag, 1)
        self.assertEqual(second.negative_theme_count, 1)

    def test_panel_features_ignore_purchases_after_the_test_cutoff(self) -> None:
        lines, surveys = generate_panel(seed=42)
        later = next(line for line in lines if line.invoice_date > TEST_AS_OF and line.quantity > 0 and not line.is_cancellation)
        trimmed = [line for line in lines if not (line.customer_id == later.customer_id and line.invoice_date > TEST_AS_OF)]
        full = customer_features(later.customer_id, lines, surveys, TEST_AS_OF, HORIZON_DAYS)
        reduced = customer_features(later.customer_id, trimmed, surveys, TEST_AS_OF, HORIZON_DAYS)
        assert full is not None and reduced is not None
        self.assertEqual(full.recency_days, reduced.recency_days)
        self.assertEqual(full.frequency, reduced.frequency)
        self.assertEqual(full.monetary_value, reduced.monetary_value)
        self.assertEqual(full.latest_nps, reduced.latest_nps)
        self.assertEqual(full.negative_theme_count, reduced.negative_theme_count)


class TemporalSplitTests(unittest.TestCase):
    def test_training_label_window_ends_before_the_test_cutoff(self) -> None:
        self.assertLessEqual(label_window_end(TRAIN_AS_OF), TEST_AS_OF)
        self.assertLess(TRAIN_AS_OF, TEST_AS_OF)
        lines, surveys = generate_panel(seed=42)
        train = build_dataset(lines, surveys, TRAIN_AS_OF, HORIZON_DAYS)
        test = build_dataset(lines, surveys, TEST_AS_OF, HORIZON_DAYS)
        self.assertTrue(all(row.as_of == TRAIN_AS_OF for row in train))
        self.assertTrue(all(row.as_of == TEST_AS_OF for row in test))
        self.assertEqual({row.churned for row in train}, {0, 1})
        self.assertEqual({row.churned for row in test}, {0, 1})

    def test_published_metrics_match_a_fresh_run(self) -> None:
        stored = json.loads(METRICS_PATH.read_text(encoding="utf-8"))
        fresh = run_experiment()
        self.assertEqual(fresh["primary_model"], "logistic_regression")
        self.assertEqual(fresh["train_rows"], 640)
        self.assertEqual(fresh["test_rows"], 640)
        self.assertAlmostEqual(fresh["test_churn_rate"], 0.4296875)
        for name in MODEL_NAMES:
            for key in ("roc_auc", "pr_auc", "ece", "top_decile_lift"):
                self.assertAlmostEqual(fresh["models"][name][key], stored["models"][name][key])
        self.assertGreater(fresh["models"]["logistic_regression"]["roc_auc"], 0.75)
        self.assertGreater(fresh["models"]["logistic_regression"]["top_decile_lift"], 2.0)
        self.assertLess(
            fresh["models"]["logistic_regression"]["ece"],
            fresh["models"]["recency_rule"]["ece"],
        )

    def test_fixture_score_file_matches_the_model(self) -> None:
        fresh = {(row["customer_id"], row["model_name"]): row for row in score_fixture()}
        with SCORE_PATH.open(encoding="utf-8", newline="") as handle:
            stored = {(row["customer_id"], row["model_name"]): row for row in csv.DictReader(handle)}
        self.assertEqual(set(fresh), set(stored))
        for key, row in fresh.items():
            self.assertEqual(row["recency_days"], stored[key]["recency_days"])
            self.assertEqual(row["monetary_value"], stored[key]["monetary_value"])
            self.assertEqual(row["latest_nps"], stored[key]["latest_nps"])
            self.assertEqual(row["churn_probability"], stored[key]["churn_probability"])
            probability = float(row["churn_probability"])
            self.assertGreaterEqual(probability, 0.0)
            self.assertLessEqual(probability, 1.0)


if __name__ == "__main__":
    unittest.main()
