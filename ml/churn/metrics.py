"""ROC-AUC, PR-AUC, calibration, and top-decile lift."""

from __future__ import annotations

import numpy as np
from sklearn.metrics import average_precision_score, roc_auc_score


def evaluate_scores(y_true: np.ndarray, probabilities: np.ndarray) -> dict:
    if len(y_true) != len(probabilities):
        raise ValueError("labels and scores must have the same length")
    if len(np.unique(y_true)) < 2:
        raise ValueError("evaluation needs both churned and retained customers")
    base_rate = float(np.mean(y_true))
    k = max(1, len(y_true) // 10)
    order = np.argsort(-probabilities, kind="mergesort")
    top_rate = float(np.mean(y_true[order[:k]]))
    ece, bins = _calibration(y_true, probabilities)
    return {
        "roc_auc": float(roc_auc_score(y_true, probabilities)),
        "pr_auc": float(average_precision_score(y_true, probabilities)),
        "ece": ece,
        "top_decile_count": k,
        "top_decile_rate": top_rate,
        "top_decile_lift": top_rate / base_rate,
        "base_rate": base_rate,
        "calibration_bins": bins,
    }


def _calibration(y_true: np.ndarray, probabilities: np.ndarray, bins: int = 10) -> tuple[float, list[dict]]:
    edges = np.linspace(0.0, 1.0, bins + 1)
    total = len(y_true)
    ece = 0.0
    table = []
    for index in range(bins):
        lower = float(edges[index])
        upper = float(edges[index + 1])
        if index == bins - 1:
            mask = (probabilities >= lower) & (probabilities <= upper)
        else:
            mask = (probabilities >= lower) & (probabilities < upper)
        count = int(mask.sum())
        if count == 0:
            continue
        predicted = float(probabilities[mask].mean())
        observed = float(y_true[mask].mean())
        ece += (count / total) * abs(observed - predicted)
        table.append(
            {
                "lower": lower,
                "upper": upper,
                "count": count,
                "mean_predicted": predicted,
                "observed_rate": observed,
            }
        )
    return ece, table
