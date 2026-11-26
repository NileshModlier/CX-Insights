"""Data-quality rules, reconciliation, and injected failures."""

from __future__ import annotations

import unittest
from datetime import datetime

from tests.test_warehouse import (
    CLASSIFICATIONS,
    FIXTURE,
    MANIFEST,
    SURVEY,
    _engine,
    _ensure_test_database,
    _postgres_ready,
    _reset,
    _rows,
    _scalar,
    _use_test_database,
)


@unittest.skipUnless(_postgres_ready(), "PostgreSQL is not running. Start it with: docker compose up -d")
class DataQualityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        _use_test_database()
        _ensure_test_database()

    def setUp(self) -> None:
        _use_test_database()
        self.engine = _engine()
        _reset(self.engine)

    def tearDown(self) -> None:
        self.engine.dispose()

    def test_clean_rules_pass_and_injected_rows_fail(self) -> None:
        from pipeline.dbt_runner import build, invoke
        from pipeline.load import load_classifications, load_manifest, load_survey, load_transactions

        load_transactions(self.engine, FIXTURE)
        load_survey(self.engine, SURVEY)
        load_manifest(self.engine, MANIFEST)
        load_classifications(self.engine, CLASSIFICATIONS)
        build()

        results = {
            row["rule_id"]: row
            for row in _rows(
                self.engine,
                "select rule_id, severity, status, exception_count from dq.dq_results order by rule_id",
            )
        }
        self.assertEqual(set(results), {
            "broken_foreign_key",
            "classified_return",
            "duplicate_response",
            "future_date",
            "invalid_csat",
            "invalid_nps",
            "negative_quantity",
            "row_count_mismatch",
        })
        for rule_id, row in results.items():
            if rule_id == "classified_return":
                self.assertEqual(row["severity"], "WARN")
                self.assertEqual(row["status"], "fail")
                self.assertEqual(row["exception_count"], 3)
            else:
                self.assertEqual(row["status"], "pass", rule_id)
                self.assertEqual(row["exception_count"], 0, rule_id)
                self.assertEqual(row["severity"], "ERROR")

        counts = {
            row["entity_name"]: row
            for row in _rows(self.engine, "select entity_name, source_count, target_count, status from dq.dq_row_counts")
        }
        self.assertEqual((counts["sales_line"]["source_count"], counts["sales_line"]["target_count"]), (14, 14))
        self.assertEqual((counts["survey_response"]["source_count"], counts["survey_response"]["target_count"]), (4, 4))
        self.assertEqual((counts["comment_theme"]["source_count"], counts["comment_theme"]["target_count"]), (4, 4))
        self.assertTrue(all(row["status"] == "pass" for row in counts.values()))
        self.assertEqual(_scalar(self.engine, "select alert_level from dq.dq_run_history"), "WARN")
        self.assertEqual(_scalar(self.engine, "select error_count from dq.dq_run_history"), 0)
        self.assertEqual(invoke("test", "--select", "tag:dq_error"), 0)

        self._insert_bad_rows()

        exceptions = _rows(
            self.engine,
            "select rule_id, entity_key from dq.dq_exceptions order by rule_id, entity_key",
        )
        by_rule: dict[str, set[str]] = {}
        for row in exceptions:
            by_rule.setdefault(row["rule_id"], set()).add(row["entity_key"])

        self.assertIn("DQ-BAD", by_rule["future_date"])
        self.assertIn("dq-future-sale", by_rule["future_date"])
        self.assertEqual(by_rule["duplicate_response"], {"DQ-DUP"})
        self.assertEqual(by_rule["invalid_nps"], {"DQ-BAD"})
        self.assertEqual(by_rule["invalid_csat"], {"DQ-BAD"})
        self.assertEqual(by_rule["negative_quantity"], {"dq-negative"})
        self.assertIn("DQ-BAD", by_rule["broken_foreign_key"])
        self.assertIn("dq-future-sale", by_rule["broken_foreign_key"])
        self.assertEqual(by_rule["row_count_mismatch"], {"sales_line", "survey_response"})
        self.assertEqual(len(by_rule["classified_return"]), 3)

        failed = invoke("test", "--select", "tag:dq_error")
        self.assertNotEqual(failed, 0)
        self.assertEqual(invoke("run", "--select", "dq_run_history"), 0)
        history = _rows(
            self.engine,
            "select alert_level, error_count, warn_count from dq.dq_run_history order by recorded_at",
        )
        self.assertEqual([row["alert_level"] for row in history], ["WARN", "ERROR"])
        self.assertGreater(history[-1]["error_count"], 0)
        self.assertEqual(history[-1]["warn_count"], 1)

    def _insert_bad_rows(self) -> None:
        from sqlalchemy import text

        keys = _rows(
            self.engine,
            """
            select
                (select survey_key from core.dim_survey where survey_name = 'Customer Satisfaction Survey') as survey_key,
                (select touchpoint_key from core.dim_touchpoint where touchpoint_name = 'Delivery') as touchpoint_key,
                (select date_key from core.dim_date where full_date = date '2010-06-01') as date_key,
                (select product_key from core.dim_product where stock_code = 'MUG-1') as product_key,
                (select customer_key from core.dim_customer where customer_id = '90001' and is_current) as customer_key
            """,
        )[0]
        self.assertIsNotNone(keys["survey_key"])
        self.assertIsNotNone(keys["touchpoint_key"])
        self.assertIsNotNone(keys["date_key"])
        self.assertIsNotNone(keys["product_key"])
        self.assertIsNotNone(keys["customer_key"])

        survey_sql = text(
            """
            insert into core.fact_survey_response (
                response_id, load_id, survey_key, customer_key, touchpoint_key, date_key,
                customer_id, invoice, order_date, start_date, end_date, recorded_date,
                nps, csat, delivery_rating, product_quality, value_for_money,
                support_quality, website_experience, touchpoint, comment_text,
                has_comment, duration_seconds, distribution_channel, data_class
            ) values (
                :response_id, 0, :survey_key, :customer_key, :touchpoint_key, :date_key,
                '90001', '100001', :order_date, :start_date, :end_date, :recorded_date,
                :nps, :csat, 3, 3, 3,
                3, 3, 'Delivery', null,
                false, 120, 'email', 'synthetic'
            )
            """
        )
        valid_when = datetime(2010, 6, 15, 10, 0, 0)
        future_when = datetime(2099, 1, 1, 0, 0, 0)
        order_when = datetime(2010, 6, 1, 9, 15, 0)
        survey_rows = [
            {
                "response_id": "DQ-DUP",
                "survey_key": keys["survey_key"],
                "customer_key": keys["customer_key"],
                "touchpoint_key": keys["touchpoint_key"],
                "date_key": keys["date_key"],
                "order_date": order_when,
                "start_date": valid_when,
                "end_date": datetime(2010, 6, 15, 10, 5, 0),
                "recorded_date": datetime(2010, 6, 15, 10, 6, 0),
                "nps": 8,
                "csat": 4,
            },
            {
                "response_id": "DQ-DUP",
                "survey_key": keys["survey_key"],
                "customer_key": keys["customer_key"],
                "touchpoint_key": keys["touchpoint_key"],
                "date_key": keys["date_key"],
                "order_date": order_when,
                "start_date": valid_when,
                "end_date": datetime(2010, 6, 15, 10, 5, 0),
                "recorded_date": datetime(2010, 6, 15, 10, 6, 0),
                "nps": 8,
                "csat": 4,
            },
            {
                "response_id": "DQ-BAD",
                "survey_key": keys["survey_key"],
                "customer_key": "dq-missing-customer",
                "touchpoint_key": keys["touchpoint_key"],
                "date_key": keys["date_key"],
                "order_date": order_when,
                "start_date": future_when,
                "end_date": datetime(2099, 1, 1, 0, 5, 0),
                "recorded_date": datetime(2099, 1, 1, 0, 6, 0),
                "nps": 11,
                "csat": 0,
            },
        ]
        sales_sql = text(
            """
            insert into core.fact_sales_line (
                line_hash, load_id, invoice, invoice_date, customer_key, product_key, date_key,
                customer_id, stock_code, quantity, unit_price, line_revenue, is_cancellation
            ) values (
                :line_hash, 0, :invoice, :invoice_date, :customer_key, :product_key, :date_key,
                '90001', :stock_code, :quantity, :unit_price, :line_revenue, :is_cancellation
            )
            """
        )
        sales_rows = [
            {
                "line_hash": "dq-negative",
                "invoice": "DQ-NEG",
                "invoice_date": datetime(2010, 6, 1, 9, 15, 0),
                "customer_key": keys["customer_key"],
                "product_key": keys["product_key"],
                "date_key": keys["date_key"],
                "stock_code": "MUG-1",
                "quantity": -5,
                "unit_price": 6.95,
                "line_revenue": -34.75,
                "is_cancellation": False,
            },
            {
                "line_hash": "dq-future-sale",
                "invoice": "DQ-FUT",
                "invoice_date": datetime(2099, 6, 1, 9, 0, 0),
                "customer_key": keys["customer_key"],
                "product_key": "dq-missing-product",
                "date_key": 20990601,
                "stock_code": "MISSING",
                "quantity": 1,
                "unit_price": 6.95,
                "line_revenue": 6.95,
                "is_cancellation": False,
            },
        ]
        with self.engine.begin() as connection:
            connection.execute(survey_sql, survey_rows)
            connection.execute(sales_sql, sales_rows)
