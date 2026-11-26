"""Classify survey comments and write the landing file."""

from __future__ import annotations

import csv
from pathlib import Path

from generator.validate import read_survey
from ml.themes.client import LlmClient
from ml.themes.prompts import PROMPT_A, PROMPT_B
from ml.themes.review import Decision, decide, parse_model_output

COLUMNS = (
    "response_id",
    "theme_code",
    "confidence",
    "review_status",
    "review_reason",
    "prompt_a_theme",
    "prompt_b_theme",
    "prompt_a_confidence",
    "prompt_b_confidence",
    "model_name",
)


def classify_comment(comment: str, client: LlmClient) -> Decision:
    if comment is None or not str(comment).strip():
        return Decision(
            theme_code="other",
            confidence=0.0,
            review_status="pending_review",
            review_reason="low_confidence",
            prompt_a_theme=None,
            prompt_b_theme=None,
            prompt_a_confidence=None,
            prompt_b_confidence=None,
            model_name="blank_comment",
        )
    text = str(comment).strip()
    first = parse_model_output(client.complete(PROMPT_A, text))
    second = parse_model_output(client.complete(PROMPT_B, text))
    return decide(first, second, client.model)


def decision_row(response_id: str, decision: Decision) -> dict[str, str]:
    return {
        "response_id": response_id,
        "theme_code": decision.theme_code or "",
        "confidence": f"{decision.confidence:.5f}",
        "review_status": decision.review_status,
        "review_reason": decision.review_reason or "",
        "prompt_a_theme": decision.prompt_a_theme or "",
        "prompt_b_theme": decision.prompt_b_theme or "",
        "prompt_a_confidence": _number(decision.prompt_a_confidence),
        "prompt_b_confidence": _number(decision.prompt_b_confidence),
        "model_name": decision.model_name,
    }


def write_classifications(path: Path, rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def classify_survey(survey_path: Path, client: LlmClient, output_path: Path) -> int:
    _, records = read_survey(survey_path)
    rows = [decision_row(record["ResponseId"], classify_comment(record["Q9"], client)) for record in records]
    write_classifications(output_path, rows)
    return len(rows)


def _number(value: float | None) -> str:
    if value is None:
        return ""
    return f"{value:.5f}"
