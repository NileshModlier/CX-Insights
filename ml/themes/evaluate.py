"""Score a prediction file against the gold set."""

from __future__ import annotations

import argparse
import csv
from pathlib import Path

from ml.themes.metrics import cohens_kappa, percent_agreement, score_labels
from ml.themes.schema import THEMES

GOLD_PATH = Path(__file__).with_name("gold.csv")


def load_labelled_csv(path: Path, label_column: str) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    if not rows:
        raise ValueError(f"{path} has no rows")
    if label_column not in rows[0]:
        raise ValueError(f"{path} needs a {label_column} column")
    return rows


def evaluation_report(gold_path: Path, prediction_path: Path) -> str:
    gold = load_labelled_csv(gold_path, "theme")
    predictions = load_labelled_csv(prediction_path, "theme")
    gold_by_id = {row["comment_id"]: row["theme"] for row in gold}
    pred_by_id = {row["comment_id"]: row["theme"] for row in predictions}
    missing = [comment_id for comment_id in gold_by_id if comment_id not in pred_by_id]
    extra = [comment_id for comment_id in pred_by_id if comment_id not in gold_by_id]
    if missing or extra:
        raise ValueError(f"prediction ids do not match the gold set (missing={len(missing)} extra={len(extra)})")
    ordered = list(gold_by_id)
    y_true = [gold_by_id[comment_id] for comment_id in ordered]
    y_pred = [pred_by_id[comment_id] or None for comment_id in ordered]
    report = score_labels(y_true, y_pred)
    comparable = [comment_id for comment_id in ordered if pred_by_id[comment_id]]
    agreement = percent_agreement(
        [gold_by_id[comment_id] for comment_id in comparable],
        [pred_by_id[comment_id] for comment_id in comparable],
    )
    kappa = cohens_kappa(
        [gold_by_id[comment_id] for comment_id in comparable],
        [pred_by_id[comment_id] for comment_id in comparable],
    )
    lines = [
        f"comments: {len(ordered)}",
        f"macro_f1: {report.macro_f1:.6f}",
        f"accuracy: {report.accuracy:.6f}",
        f"agreement: {agreement:.6f}",
        f"kappa: {kappa:.6f}",
        "theme precision recall f1 support",
    ]
    for item in report.per_class:
        lines.append(
            f"{item.theme} {item.precision:.6f} {item.recall:.6f} {item.f1:.6f} {item.support}"
        )
    prompt_line = _prompt_agreement(predictions, ordered)
    if prompt_line:
        lines.append(prompt_line)
    return "\n".join(lines)


def _prompt_agreement(predictions: list[dict[str, str]], ordered: list[str]) -> str | None:
    by_id = {row["comment_id"]: row for row in predictions}
    if "prompt_a_theme" not in by_id[ordered[0]] or "prompt_b_theme" not in by_id[ordered[0]]:
        return None
    paired = []
    for comment_id in ordered:
        row = by_id[comment_id]
        left = row.get("prompt_a_theme") or ""
        right = row.get("prompt_b_theme") or ""
        if left in THEMES and right in THEMES:
            paired.append((left, right))
    if not paired:
        return "prompt_agreement: n/a"
    left = [item[0] for item in paired]
    right = [item[1] for item in paired]
    return (
        f"prompt_agreement: {percent_agreement(left, right):.6f} "
        f"prompt_kappa: {cohens_kappa(left, right):.6f} "
        f"paired: {len(paired)}"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Score theme predictions against the gold set.")
    parser.add_argument("--gold", type=Path, default=GOLD_PATH)
    parser.add_argument("--predictions", type=Path, required=True)
    args = parser.parse_args(argv)
    print(evaluation_report(args.gold, args.predictions))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
