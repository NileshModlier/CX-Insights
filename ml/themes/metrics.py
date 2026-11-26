"""Precision, recall, macro F1, and agreement for the seven themes."""

from __future__ import annotations

from dataclasses import dataclass

from ml.themes.schema import THEMES


@dataclass(frozen=True)
class ClassScore:
    theme: str
    precision: float
    recall: float
    f1: float
    support: int


@dataclass(frozen=True)
class ThemeReport:
    per_class: tuple[ClassScore, ...]
    macro_f1: float
    accuracy: float


def score_labels(y_true: list[str], y_pred: list[str | None]) -> ThemeReport:
    """Score theme labels. A null prediction is a miss on the true theme and predicts nothing."""
    if len(y_true) != len(y_pred):
        raise ValueError("gold labels and predictions must have the same length")
    if not y_true:
        raise ValueError("at least one label is required")
    _require_themes(y_true, "gold")
    _require_themes([label for label in y_pred if label is not None], "prediction")
    per_class = tuple(_score_theme(theme, y_true, y_pred) for theme in THEMES)
    correct = sum(truth == pred for truth, pred in zip(y_true, y_pred))
    return ThemeReport(
        per_class=per_class,
        macro_f1=sum(item.f1 for item in per_class) / len(THEMES),
        accuracy=correct / len(y_true),
    )


def percent_agreement(left: list[str], right: list[str]) -> float:
    if len(left) != len(right) or not left:
        raise ValueError("agreement requires two non-empty lists of the same length")
    _require_themes(left, "left")
    _require_themes(right, "right")
    return sum(a == b for a, b in zip(left, right)) / len(left)


def cohens_kappa(left: list[str], right: list[str]) -> float:
    if len(left) != len(right) or not left:
        raise ValueError("kappa requires two non-empty lists of the same length")
    _require_themes(left, "left")
    _require_themes(right, "right")
    n = len(left)
    observed = sum(a == b for a, b in zip(left, right)) / n
    labels = set(left) | set(right)
    expected = sum((left.count(label) / n) * (right.count(label) / n) for label in labels)
    if expected == 1:
        return 1.0
    return (observed - expected) / (1 - expected)


def _score_theme(theme: str, y_true: list[str], y_pred: list[str | None]) -> ClassScore:
    tp = fp = fn = 0
    for truth, pred in zip(y_true, y_pred):
        if pred == theme and truth == theme:
            tp += 1
        elif pred == theme and truth != theme:
            fp += 1
        elif truth == theme and pred != theme:
            fn += 1
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if precision + recall else 0.0
    return ClassScore(theme=theme, precision=precision, recall=recall, f1=f1, support=tp + fn)


def _require_themes(labels: list[str], name: str) -> None:
    unknown = sorted({label for label in labels if label not in THEMES})
    if unknown:
        raise ValueError(f"{name} has labels outside the theme list: {', '.join(unknown)}")
