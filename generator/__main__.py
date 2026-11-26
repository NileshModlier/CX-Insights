"""Command line entry point: python -m generator"""

from __future__ import annotations

import argparse
from datetime import datetime
from pathlib import Path

from generator.generate import GenerationError, generate
from generator.spec import INBOX_DIR, display_path
from generator.transactions import TransactionFileError, parse_timestamp


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Generate a synthetic Qualtrics Customer Satisfaction Survey "
            "from Online Retail II transactions."
        )
    )
    parser.add_argument(
        "--transactions",
        type=Path,
        default=None,
        help=(
            "UCI workbook or a CSV with the same columns. "
            "Defaults to data/inbox/online_retail_II.xlsx when that file is present, "
            "otherwise the invented fixture."
        ),
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=INBOX_DIR / "customer_satisfaction_survey.csv",
        help="Survey CSV to write. The manifest and about file are written beside it.",
    )
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Maximum number of responses. Default: one response for every eligible customer.",
    )
    parser.add_argument(
        "--as-of",
        dest="as_of",
        default=None,
        help="Simulation clock, YYYY-MM-DD or YYYY-MM-DD HH:MM:SS. Cannot be in the future.",
    )
    parser.add_argument(
        "--validate",
        action="store_true",
        help="Validate an existing export instead of writing a new one.",
    )
    args = parser.parse_args(argv)

    if args.validate:
        from generator.validate import main as validate_main

        forwarded: list[str] = ["--survey", str(args.output)]
        if args.transactions is not None:
            forwarded.extend(["--transactions", str(args.transactions)])
        return validate_main(forwarded)

    as_of = None
    if args.as_of:
        try:
            as_of = parse_timestamp(args.as_of)
        except TransactionFileError as exc:
            print(exc)
            return 2

    try:
        result = generate(
            transactions_path=args.transactions,
            survey_path=args.output,
            seed=args.seed,
            limit=args.limit,
            as_of=as_of,
            now=datetime.now(),
        )
    except (GenerationError, TransactionFileError) as exc:
        print(exc)
        return 1

    print(f"Source: {result.about['source_path']} ({result.about['source_kind']})")
    print(f"Survey: {display_path(result.survey_path)}")
    print(f"Manifest: {display_path(result.manifest_path)}")
    print(f"Responses: {result.about['row_count']}")
    print(f"As of: {result.about['as_of']}")
    print(f"Seed: {result.about['seed']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
