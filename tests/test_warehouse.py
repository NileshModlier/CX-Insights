"""Incremental load, duplicate files, customer SCD, and fact consistency."""

from __future__ import annotations

import os
import unittest
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from generator.transactions import Line
from pipeline.load import line_hash
from pipeline.settings import ROOT

FIXTURE = ROOT / "data" / "reference" / "transactions_fixture.csv"
SURVEY = ROOT / "data" / "inbox" / "customer_satisfaction_survey.csv"
MANIFEST = ROOT / "data" / "inbox" / "customer_satisfaction_survey_manifest.csv"
CLASSIFICATIONS = ROOT / "data" / "inbox" / "comment_classification.csv"
CHURN_SCORES = ROOT / "data" / "inbox" / "churn_score.csv"

LINE_HEADER = "Invoice,StockCode,Description,Quantity,InvoiceDate,Price,Customer ID,Country\n"
SCHEMAS = ("marts", "dq", "core", "staging", "raw", "snapshots", "landing", "ops")


def _postgres_ready() -> bool:
    try:
        from sqlalchemy import create_engine, text

        from pipeline.settings import admin_url

        engine = create_engine(admin_url(), future=True)
        with engine.connect() as connection:
            connection.execute(text("select 1"))
        engine.dispose()
        return True
    except Exception:
        return False


def _use_test_database() -> None:
    os.environ["CX_DB_HOST"] = "localhost"
    os.environ["CX_DB_PORT"] = "5435"
    os.environ["CX_DB_USER"] = "cx"
    os.environ["CX_DB_PASSWORD"] = "cx"
    os.environ["CX_DB_NAME"] = "cx_insights_test"
    os.environ.pop("CX_DATABASE_URL", None)


def _ensure_test_database() -> None:
    from sqlalchemy import create_engine, text

    from pipeline.settings import admin_url

    engine = create_engine(admin_url(), future=True, isolation_level="AUTOCOMMIT")
    with engine.connect() as connection:
        exists = connection.execute(
            text("select 1 from pg_database where datname = 'cx_insights_test'")
        ).scalar()
        if exists is None:
            connection.execute(text("create database cx_insights_test"))
    engine.dispose()


def _engine():
    from sqlalchemy import create_engine

    from pipeline.settings import database_url

    return create_engine(database_url(), future=True)


def _reset(engine) -> None:
    from sqlalchemy import text

    from pipeline.db import ensure_landing

    with engine.begin() as connection:
        for schema in SCHEMAS:
            connection.execute(text(f"drop schema if exists {schema} cascade"))
    ensure_landing(engine)


def _write_lines(path: Path, rows: list[str]) -> None:
    path.write_text(LINE_HEADER + "".join(row if row.endswith("\n") else row + "\n" for row in rows), encoding="utf-8")


def _scalar(engine, sql: str):
    from sqlalchemy import text

    with engine.connect() as connection:
        return connection.execute(text(sql)).scalar()


def _rows(engine, sql: str):
    from sqlalchemy import text

    with engine.connect() as connection:
        return connection.execute(text(sql)).mappings().all()


class LineIdentityTests(unittest.TestCase):
    def test_repeated_business_tuple_gets_a_second_hash(self) -> None:
        line = Line(
            invoice="1",
            stock_code="MUG-1",
            description="CERAMIC MUG",
            quantity=2,
            invoice_date=datetime(2010, 6, 1, 9, 0),
            price=5.0,
            customer_id="1",
            country="United Kingdom",
            source_row=1,
        )
        self.assertNotEqual(line_hash(line, 1), line_hash(line, 2))
        self.assertEqual(line_hash(line, 1), line_hash(line, 1))


@unittest.skipUnless(_postgres_ready(), "PostgreSQL is not running. Start it with: docker compose up -d")
class WarehouseTests(unittest.TestCase):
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

    def test_duplicate_file_does_not_move_the_watermark(self) -> None:
        from pipeline.load import high_watermark, load_transactions

        with self._temp_dir() as directory:
            path = Path(directory) / "batch.csv"
            _write_lines(
                path,
                [
                    "A1,MUG-1,CERAMIC MUG,2,2010-06-01 09:00:00,5.00,91001,United Kingdom",
                    "A2,BOX-1,GIFT BOX,1,2010-06-02 09:00:00,3.00,91002,France",
                ],
            )
            first = load_transactions(self.engine, path)
            second = load_transactions(self.engine, path)

        self.assertEqual(first.status, "loaded")
        self.assertEqual(first.rows_inserted, 2)
        self.assertEqual(first.watermark, datetime(2010, 6, 2, 9, 0))
        self.assertEqual(second.status, "skipped_duplicate")
        self.assertEqual(second.rows_inserted, 0)
        self.assertEqual(_scalar(self.engine, "select count(*) from landing.transaction_line"), 2)
        self.assertEqual(high_watermark(self.engine, "transactions"), datetime(2010, 6, 2, 9, 0))
        self.assertEqual(
            _scalar(
                self.engine,
                "select count(*) from ops.load_log where source_name = 'transactions' and status = 'skipped_duplicate'",
            ),
            1,
        )

    def test_overlapping_file_inserts_only_new_lines(self) -> None:
        from pipeline.load import high_watermark, load_transactions

        with self._temp_dir() as directory:
            first_path = Path(directory) / "first.csv"
            second_path = Path(directory) / "second.csv"
            _write_lines(
                first_path,
                ["A1,MUG-1,CERAMIC MUG,2,2010-06-01 09:00:00,5.00,91001,United Kingdom"],
            )
            _write_lines(
                second_path,
                [
                    "A1,MUG-1,CERAMIC MUG,2,2010-06-01 09:00:00,5.00,91001,United Kingdom",
                    "A3,MUG-1,CERAMIC MUG,1,2010-07-01 09:00:00,5.00,91001,United Kingdom",
                ],
            )
            load_transactions(self.engine, first_path)
            second = load_transactions(self.engine, second_path)

        self.assertEqual(second.status, "loaded")
        self.assertEqual(second.rows_read, 2)
        self.assertEqual(second.rows_inserted, 1)
        self.assertEqual(second.rows_skipped, 1)
        self.assertEqual(_scalar(self.engine, "select count(*) from landing.transaction_line"), 2)
        self.assertEqual(high_watermark(self.engine, "transactions"), datetime(2010, 7, 1, 9, 0))

    def test_incremental_load_scd_and_fact_consistency(self) -> None:
        from pipeline.dbt_runner import build, generate_docs
        from pipeline.load import high_watermark, load_churn_scores, load_classifications, load_manifest, load_survey, load_transactions

        load_transactions(self.engine, FIXTURE)
        load_survey(self.engine, SURVEY)
        load_manifest(self.engine, MANIFEST)
        load_classifications(self.engine, CLASSIFICATIONS)
        load_churn_scores(self.engine, CHURN_SCORES)
        build()

        sales_after_first_build = _scalar(self.engine, "select count(*) from core.fact_sales_line")
        surveys_after_first_build = _scalar(self.engine, "select count(*) from core.fact_survey_response")
        self.assertEqual(sales_after_first_build, 14)
        self.assertEqual(surveys_after_first_build, 4)
        self.assertEqual(_scalar(self.engine, "select count(*) from core.fact_comment_theme"), 4)
        self.assertEqual(
            _scalar(self.engine, "select count(*) from core.dim_customer where customer_id = '90001'"),
            1,
        )

        survey_again = load_survey(self.engine, SURVEY)
        manifest_again = load_manifest(self.engine, MANIFEST)
        transactions_again = load_transactions(self.engine, FIXTURE)
        self.assertEqual(survey_again.status, "skipped_duplicate")
        self.assertEqual(manifest_again.status, "skipped_duplicate")
        self.assertEqual(transactions_again.status, "skipped_duplicate")
        build()
        self.assertEqual(_scalar(self.engine, "select count(*) from core.fact_sales_line"), sales_after_first_build)
        self.assertEqual(
            _scalar(self.engine, "select count(*) from core.fact_survey_response"),
            surveys_after_first_build,
        )

        with self._temp_dir() as directory:
            overlap = Path(directory) / "overlap.csv"
            _write_lines(
                overlap,
                [
                    "100001,MUG-1,CERAMIC MUG,12,2010-06-01 09:15:00,6.95,90001,United Kingdom",
                    "B90001,MUG-1,CERAMIC MUG,1,2010-12-15 10:00:00,5.00,90001,France",
                ],
            )
            overlap_result = load_transactions(self.engine, overlap)

        self.assertEqual(overlap_result.rows_inserted, 1)
        self.assertEqual(overlap_result.rows_skipped, 1)
        self.assertEqual(high_watermark(self.engine, "transactions"), datetime(2010, 12, 15, 10, 0))
        build()
        generate_docs()

        self.assertEqual(_scalar(self.engine, "select count(*) from core.fact_sales_line"), 15)
        self.assertEqual(
            _scalar(self.engine, "select count(*) from landing.transaction_line"),
            _scalar(self.engine, "select count(*) from core.fact_sales_line"),
        )
        self.assertEqual(
            _scalar(self.engine, "select count(*) from landing.survey_response"),
            _scalar(self.engine, "select count(*) from core.fact_survey_response"),
        )
        self.assertEqual(
            _scalar(
                self.engine,
                """
                select count(*)
                from landing.survey_manifest as manifest
                join core.fact_comment_theme as themed on themed.response_id = manifest.response_id
                join core.dim_theme as theme on theme.theme_key = themed.theme_key
                where themed.seed_theme_code = manifest.theme
                  and themed.sentiment = manifest.sentiment
                """,
            ),
            4,
        )
        self.assertEqual(
            _scalar(self.engine, "select accepted_count from marts.theme_summary where theme_code = 'delivery'"),
            1,
        )
        self.assertEqual(
            _scalar(self.engine, "select accepted_count from marts.theme_summary where theme_code = 'other'"),
            1,
        )
        self.assertEqual(
            _scalar(self.engine, "select pending_review_count from marts.theme_summary where theme_code = 'other'"),
            2,
        )
        self.assertEqual(_scalar(self.engine, "select count(*) from marts.theme_review_queue"), 2)
        self.assertEqual(_scalar(self.engine, "select count(*) from core.fact_churn_score"), 6)
        self.assertEqual(
            _scalar(
                self.engine,
                """
                select monetary_value
                from core.fact_churn_score
                where customer_id = '90001' and model_name = 'recency_rule'
                """,
            ),
            Decimal("133.80"),
        )
        self.assertIsNone(
            _scalar(
                self.engine,
                "select latest_nps from core.fact_churn_score where customer_id = '90001' and model_name = 'logistic_regression'",
            )
        )
        self.assertEqual(
            _scalar(
                self.engine,
                "select latest_nps from core.fact_churn_score where customer_id = '90002' and model_name = 'gradient_boosting'",
            ),
            6,
        )
        self.assertEqual(
            _scalar(
                self.engine,
                "select negative_theme_count from core.fact_churn_score where customer_id = '90002' and model_name = 'gradient_boosting'",
            ),
            1,
        )
        self.assertEqual(
            _scalar(
                self.engine,
                """
                select count(*)
                from core.fact_sales_line
                where line_revenue is distinct from (quantity * unit_price)::numeric(18, 6)
                """,
            ),
            0,
        )
        self.assertIsNone(
            _scalar(
                self.engine,
                "select customer_key from core.fact_sales_line where invoice = '300001'",
            )
        )

        versions = _rows(
            self.engine,
            """
            select country, is_current, version_number
            from core.dim_customer
            where customer_id = '90001'
            order by version_number
            """,
        )
        self.assertEqual([row["country"] for row in versions], ["United Kingdom", "France"])
        self.assertEqual([row["is_current"] for row in versions], [False, True])

        june_country = _scalar(
            self.engine,
            """
            select customers.country
            from core.fact_sales_line as sales
            join core.dim_customer as customers
              on customers.customer_key = sales.customer_key
             and sales.invoice_date >= customers.effective_from
             and sales.invoice_date < customers.effective_to
            where sales.invoice = '100001'
            limit 1
            """,
        )
        december_country = _scalar(
            self.engine,
            """
            select customers.country
            from core.fact_sales_line as sales
            join core.dim_customer as customers
              on customers.customer_key = sales.customer_key
             and sales.invoice_date >= customers.effective_from
             and sales.invoice_date < customers.effective_to
            where sales.invoice = 'B90001'
            """,
        )
        self.assertEqual(june_country, "United Kingdom")
        self.assertEqual(december_country, "France")
        self.assertTrue((ROOT / "dbt" / "target" / "index.html").exists())

    def _temp_dir(self):
        import tempfile

        return tempfile.TemporaryDirectory()
