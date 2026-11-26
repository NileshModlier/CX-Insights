"""Churn label window, feature names, and model names."""

from __future__ import annotations

from datetime import datetime, timedelta

HORIZON_DAYS = 90
TRAIN_AS_OF = datetime(2010, 6, 30, 23, 59, 59)
TEST_AS_OF = datetime(2010, 12, 31, 23, 59, 59)
FIXTURE_AS_OF = datetime(2010, 6, 1, 23, 59, 59)
PANEL_SEED = 42

FEATURE_NAMES = (
    "recency_days",
    "frequency",
    "monetary_value",
    "cancellation_rate",
    "latest_nps",
    "latest_csat",
    "detractor_flag",
    "negative_theme_count",
)

MODEL_NAMES = (
    "recency_rule",
    "logistic_regression",
    "gradient_boosting",
)


def label_window_end(as_of: datetime) -> datetime:
    return as_of + timedelta(days=HORIZON_DAYS)
