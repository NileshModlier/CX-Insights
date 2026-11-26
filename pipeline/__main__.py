"""Load source files and build the warehouse.

Examples:

    python -m pipeline run
    python -m pipeline load --transactions data/reference/transactions_fixture.csv
    python -m pipeline build
"""

from __future__ import annotations

import argparse
from pathlib import Path

from sqlalchemy import create_engine

from generator.spec import INBOX_DIR, resolve_transactions_path
from pipeline.dbt_runner import build, generate_docs
from pipeline.load import load_churn_scores, load_classifications, load_manifest, load_survey, load_transactions
from pipeline.settings import database_url


def _print_result(result) -> None:
    watermark = result.watermark.strftime("%Y-%m-%d %H:%M:%S") if result.watermark else "-"
    print(
        f"{result.source_name}: {result.status} "
        f"read={result.rows_read} inserted={result.rows_inserted} "
        f"skipped={result.rows_skipped} watermark={watermark} "
        f"file={result.file_name}"
    )


def _engine():
    return create_engine(database_url(), future=True)


def _load(
    transactions: Path | None,
    survey: Path | None,
    manifest: Path | None,
    classifications: Path | None,
    churn_scores: Path | None,
) -> int:
    engine = _engine()
    if transactions is not None:
        _print_result(load_transactions(engine, transactions))
    if survey is not None:
        _print_result(load_survey(engine, survey))
    if manifest is not None:
        _print_result(load_manifest(engine, manifest))
    if classifications is not None:
        _print_result(load_classifications(engine, classifications))
    if churn_scores is not None:
        _print_result(load_churn_scores(engine, churn_scores))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Load CX Insights sources and build the dbt warehouse.")
    parser.add_argument("command", choices=("load", "build", "docs", "run"))
    parser.add_argument("--transactions", type=Path, default=None)
    parser.add_argument("--survey", type=Path, default=None)
    parser.add_argument("--manifest", type=Path, default=None)
    parser.add_argument("--classifications", type=Path, default=None)
    parser.add_argument("--churn-scores", type=Path, default=None)
    args = parser.parse_args(argv)

    if args.command == "build":
        build()
        return 0
    if args.command == "docs":
        generate_docs()
        print("dbt docs written to dbt/target")
        return 0

    transactions = args.transactions
    survey = args.survey
    manifest = args.manifest
    classifications = args.classifications
    churn_scores = args.churn_scores
    if args.command == "run" and transactions is None and survey is None and manifest is None and classifications is None and churn_scores is None:
        transactions = resolve_transactions_path()
        default_survey = INBOX_DIR / "customer_satisfaction_survey.csv"
        default_manifest = INBOX_DIR / "customer_satisfaction_survey_manifest.csv"
        default_classifications = INBOX_DIR / "comment_classification.csv"
        default_churn_scores = INBOX_DIR / "churn_score.csv"
        if default_survey.exists():
            survey = default_survey
        if default_manifest.exists():
            manifest = default_manifest
        if default_classifications.exists():
            classifications = default_classifications
        if default_churn_scores.exists():
            churn_scores = default_churn_scores

    if args.command in {"load", "run"}:
        if transactions is None and survey is None and manifest is None and classifications is None and churn_scores is None:
            parser.error("pass --transactions, --survey, --manifest, --classifications, or --churn-scores")
        _load(transactions, survey, manifest, classifications, churn_scores)
    if args.command == "run":
        build()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
