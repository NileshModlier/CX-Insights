"""Recency rule, logistic regression, and gradient boosting."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from sklearn.ensemble import GradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

from ml.churn.contract import MODEL_NAMES
from ml.churn.features import FeatureRow


@dataclass(frozen=True)
class TrainedModels:
    logistic: LogisticRegression
    boosting: GradientBoostingClassifier
    scaler: StandardScaler
    nps_fill: float
    csat_fill: float
    recency_scale: float

    def predict(self, model_name: str, rows: list[FeatureRow]) -> np.ndarray:
        if model_name not in MODEL_NAMES:
            raise ValueError(f"unknown model {model_name}")
        if model_name == "recency_rule":
            recency = np.asarray([row.recency_days for row in rows], dtype=float)
            return recency / (recency + self.recency_scale)
        matrix = feature_matrix(rows, self.nps_fill, self.csat_fill)
        if model_name == "logistic_regression":
            return self.logistic.predict_proba(self.scaler.transform(matrix))[:, 1]
        return self.boosting.predict_proba(matrix)[:, 1]


def fit_models(train_rows: list[FeatureRow]) -> TrainedModels:
    if len(train_rows) < 20:
        raise ValueError("need at least 20 training customers")
    labels = {row.churned for row in train_rows}
    if labels != {0, 1}:
        raise ValueError("training data needs both churned and retained customers")
    nps_fill = _median([row.latest_nps for row in train_rows if row.latest_nps is not None], default=8.0)
    csat_fill = _median([row.latest_csat for row in train_rows if row.latest_csat is not None], default=4.0)
    recency_scale = _median([row.recency_days for row in train_rows], default=1.0)
    if recency_scale <= 0:
        recency_scale = 1.0
    matrix = feature_matrix(train_rows, nps_fill, csat_fill)
    target = np.asarray([row.churned for row in train_rows], dtype=int)
    scaler = StandardScaler()
    scaled = scaler.fit_transform(matrix)
    logistic = LogisticRegression(max_iter=1000, random_state=42)
    logistic.fit(scaled, target)
    boosting = GradientBoostingClassifier(
        n_estimators=80,
        max_depth=2,
        learning_rate=0.08,
        subsample=1.0,
        random_state=42,
    )
    boosting.fit(matrix, target)
    return TrainedModels(
        logistic=logistic,
        boosting=boosting,
        scaler=scaler,
        nps_fill=nps_fill,
        csat_fill=csat_fill,
        recency_scale=recency_scale,
    )


def feature_matrix(rows: list[FeatureRow], nps_fill: float, csat_fill: float) -> np.ndarray:
    return np.asarray(
        [
            [
                row.recency_days,
                row.frequency,
                float(row.monetary_value),
                float(row.cancellation_rate),
                nps_fill if row.latest_nps is None else row.latest_nps,
                csat_fill if row.latest_csat is None else row.latest_csat,
                row.detractor_flag,
                row.negative_theme_count,
            ]
            for row in rows
        ],
        dtype=float,
    )


def _median(values: list[int], default: float) -> float:
    if not values:
        return default
    return float(np.median(np.asarray(values, dtype=float)))
