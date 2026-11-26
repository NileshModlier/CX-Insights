"""Turn two structured model outputs into an accept or review decision."""

from __future__ import annotations

import json
from dataclasses import dataclass

from pydantic import ValidationError

from ml.themes.schema import CONFIDENCE_THRESHOLD, ThemeClassification


@dataclass(frozen=True)
class PromptOutcome:
    theme: str | None
    confidence: float | None
    error: str | None


@dataclass(frozen=True)
class Decision:
    theme_code: str | None
    confidence: float
    review_status: str
    review_reason: str | None
    prompt_a_theme: str | None
    prompt_b_theme: str | None
    prompt_a_confidence: float | None
    prompt_b_confidence: float | None
    model_name: str


def parse_model_output(raw: str) -> PromptOutcome:
    try:
        payload = json.loads(raw)
        parsed = ThemeClassification.model_validate(payload)
    except (json.JSONDecodeError, ValidationError, TypeError):
        return PromptOutcome(theme=None, confidence=None, error="invalid_schema")
    return PromptOutcome(theme=parsed.theme, confidence=parsed.confidence, error=None)


def decide(first: PromptOutcome, second: PromptOutcome, model_name: str) -> Decision:
    if first.error or second.error:
        return _decision(
            theme_code=None,
            confidence=0.0,
            review_status="pending_review",
            review_reason="invalid_schema",
            first=first,
            second=second,
            model_name=model_name,
        )
    confidence = min(first.confidence or 0.0, second.confidence or 0.0)
    if first.theme != second.theme:
        return _decision(
            theme_code=None,
            confidence=confidence,
            review_status="pending_review",
            review_reason="prompt_disagreement",
            first=first,
            second=second,
            model_name=model_name,
        )
    if confidence < CONFIDENCE_THRESHOLD:
        return _decision(
            theme_code=first.theme,
            confidence=confidence,
            review_status="pending_review",
            review_reason="low_confidence",
            first=first,
            second=second,
            model_name=model_name,
        )
    return _decision(
        theme_code=first.theme,
        confidence=confidence,
        review_status="accepted",
        review_reason=None,
        first=first,
        second=second,
        model_name=model_name,
    )


def _decision(
    theme_code: str | None,
    confidence: float,
    review_status: str,
    review_reason: str | None,
    first: PromptOutcome,
    second: PromptOutcome,
    model_name: str,
) -> Decision:
    return Decision(
        theme_code=theme_code,
        confidence=confidence,
        review_status=review_status,
        review_reason=review_reason,
        prompt_a_theme=first.theme,
        prompt_b_theme=second.theme,
        prompt_a_confidence=first.confidence,
        prompt_b_confidence=second.confidence,
        model_name=model_name,
    )
