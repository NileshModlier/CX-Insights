"""Theme labels, the JSON schema, and the review threshold."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

THEMES = ("delivery", "quality", "value", "support", "website", "returns", "other")
ThemeName = Literal["delivery", "quality", "value", "support", "website", "returns", "other"]
REVIEW_STATUSES = ("accepted", "pending_review")
REVIEW_REASONS = ("prompt_disagreement", "invalid_schema", "low_confidence")
CONFIDENCE_THRESHOLD = 0.6

THEME_JSON_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "theme": {"type": "string", "enum": list(THEMES)},
        "confidence": {"type": "number", "minimum": 0, "maximum": 1},
        "rationale": {"type": "string", "minLength": 1, "maxLength": 400},
    },
    "required": ["theme", "confidence", "rationale"],
}


class ThemeClassification(BaseModel):
    """One structured theme label. Extra keys and out-of-range scores are rejected."""

    model_config = ConfigDict(extra="forbid")

    theme: ThemeName
    confidence: float = Field(ge=0, le=1)
    rationale: str = Field(min_length=1, max_length=400)

    @field_validator("confidence")
    @classmethod
    def confidence_is_finite(cls, value: float) -> float:
        if value != value or value in {float("inf"), float("-inf")}:
            raise ValueError("confidence must be finite")
        return value
