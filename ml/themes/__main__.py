"""Classify a survey export or score predictions against the gold set."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from ml.themes.classify import classify_survey
from ml.themes.client import client_from_env
from ml.themes.evaluate import evaluation_report, GOLD_PATH


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Classify comments or score a gold-set prediction file.")
    subcommands = parser.add_subparsers(dest="command", required=True)

    classify = subcommands.add_parser("classify", help="Label Q9 comments and write a classification file.")
    classify.add_argument("--survey", type=Path, required=True)
    classify.add_argument("--output", type=Path, required=True)

    evaluate = subcommands.add_parser("evaluate", help="Score predictions against the 150 gold comments.")
    evaluate.add_argument("--gold", type=Path, default=GOLD_PATH)
    evaluate.add_argument("--predictions", type=Path, required=True)

    args = parser.parse_args(argv)
    if args.command == "classify":
        count = classify_survey(args.survey, client_from_env(), args.output)
        print(f"wrote {count} classifications to {args.output}")
        return 0
    print(evaluation_report(args.gold, args.predictions))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
