"""Train on the earlier cutoff, score the later cutoff, and score the fixture."""

from __future__ import annotations

import csv
import json
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import numpy as np

from generator.transactions import load_lines, parse_timestamp
from generator.validate import read_manifest
from ml.churn.contract import (
    FIXTURE_AS_OF,
    HORIZON_DAYS,
    MODEL_NAMES,
    PANEL_SEED,
    TEST_AS_OF,
    TRAIN_AS_OF,
    label_window_end,
)
from ml.churn.features import FeatureRow, LineEvent, SurveyEvent, build_dataset
from ml.churn.metrics import evaluate_scores
from ml.churn.models import fit_models
from ml.churn.panel import generate_panel
from pipeline.settings import ROOT

METRICS_PATH = Path(__file__).with_name("metrics.json")
SCORE_PATH = ROOT / "data" / "inbox" / "churn_score.csv"
FIXTURE_LINES = ROOT / "data" / "reference" / "transactions_fixture.csv"
FIXTURE_MANIFEST = ROOT / "data" / "inbox" / "customer_satisfaction_survey_manifest.csv"

SCORE_COLUMNS = (
    "customer_id",
    "score_date",
    "model_name",
    "recency_days",
    "frequency",
    "monetary_value",
    "cancellation_rate",
    "latest_nps",
    "latest_csat",
    "detractor_flag",
    "negative_theme_count",
    "churn_probability",
)


def run_experiment(seed: int = PANEL_SEED) -> dict:
    if label_window_end(TRAIN_AS_OF) > TEST_AS_OF:
        raise RuntimeError("the training label window must end on or before the test cutoff")
    lines, surveys = generate_panel(seed=seed)
    train_rows = build_dataset(lines, surveys, TRAIN_AS_OF, HORIZON_DAYS)
    test_rows = build_dataset(lines, surveys, TEST_AS_OF, HORIZON_DAYS)
    trained = fit_models(train_rows)
    model_metrics = {}
    for name in MODEL_NAMES:
        probabilities = trained.predict(name, test_rows)
        labels = np.asarray([row.churned for row in test_rows], dtype=int)
        model_metrics[name] = evaluate_scores(labels, probabilities)
    primary = max(
        MODEL_NAMES,
        key=lambda name: (model_metrics[name]["pr_auc"], model_metrics[name]["roc_auc"], name),
    )
    report = {
        "seed": seed,
        "horizon_days": HORIZON_DAYS,
        "train_as_of": TRAIN_AS_OF.strftime("%Y-%m-%d %H:%M:%S"),
        "test_as_of": TEST_AS_OF.strftime("%Y-%m-%d %H:%M:%S"),
        "train_label_end": label_window_end(TRAIN_AS_OF).strftime("%Y-%m-%d %H:%M:%S"),
        "train_rows": len(train_rows),
        "test_rows": len(test_rows),
        "train_churn_rate": _rate(train_rows),
        "test_churn_rate": _rate(test_rows),
        "nps_fill": trained.nps_fill,
        "csat_fill": trained.csat_fill,
        "recency_scale": trained.recency_scale,
        "primary_model": primary,
        "models": model_metrics,
    }
    return report


def score_fixture(seed: int = PANEL_SEED) -> list[dict[str, str]]:
    lines, surveys = generate_panel(seed=seed)
    trained = fit_models(build_dataset(lines, surveys, TRAIN_AS_OF, HORIZON_DAYS))
    fixture_rows = build_dataset(*fixture_events(), FIXTURE_AS_OF, HORIZON_DAYS)
    scored: list[dict[str, str]] = []
    for name in MODEL_NAMES:
        probabilities = trained.predict(name, fixture_rows)
        for row, probability in zip(fixture_rows, probabilities):
            scored.append(_score_record(row, name, float(probability)))
    scored.sort(key=lambda item: (item["customer_id"], item["model_name"]))
    return scored


def write_outputs(report: dict, scores: list[dict[str, str]]) -> None:
    METRICS_PATH.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    SCORE_PATH.parent.mkdir(parents=True, exist_ok=True)
    with SCORE_PATH.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=SCORE_COLUMNS)
        writer.writeheader()
        writer.writerows(scores)


def fixture_events() -> tuple[list[LineEvent], list[SurveyEvent]]:
    lines = []
    for line in load_lines(FIXTURE_LINES):
        if not line.customer_id:
            continue
        lines.append(
            LineEvent(
                customer_id=line.customer_id,
                invoice=line.invoice,
                invoice_date=line.invoice_date,
                quantity=line.quantity,
                unit_price=Decimal(str(line.price)).quantize(Decimal("0.01")),
                is_cancellation=line.invoice.upper().startswith("C") or line.quantity < 0,
            )
        )
    surveys = []
    for row in read_manifest(FIXTURE_MANIFEST):
        surveys.append(
            SurveyEvent(
                customer_id=row["customer_id"],
                survey_at=parse_timestamp(row["survey_start"]),
                nps=int(row["nps"]),
                csat=int(row["csat"]),
                sentiment=row["sentiment"],
            )
        )
    return lines, surveys


def _score_record(row: FeatureRow, model_name: str, probability: float) -> dict[str, str]:
    return {
        "customer_id": row.customer_id,
        "score_date": row.as_of.strftime("%Y-%m-%d %H:%M:%S"),
        "model_name": model_name,
        "recency_days": str(row.recency_days),
        "frequency": str(row.frequency),
        "monetary_value": f"{row.monetary_value:.2f}",
        "cancellation_rate": f"{row.cancellation_rate:.6f}",
        "latest_nps": "" if row.latest_nps is None else str(row.latest_nps),
        "latest_csat": "" if row.latest_csat is None else str(row.latest_csat),
        "detractor_flag": str(row.detractor_flag),
        "negative_theme_count": str(row.negative_theme_count),
        "churn_probability": f"{probability:.6f}",
    }


def _rate(rows: list[FeatureRow]) -> float:
    return float(sum(row.churned for row in rows) / len(rows))


def main() -> None:
    report = run_experiment()
    scores = score_fixture()
    write_outputs(report, scores)
    print(
        f"train={report['train_rows']} test={report['test_rows']} "
        f"primary={report['primary_model']} "
        f"test_churn_rate={report['test_churn_rate']:.4f}"
    )
    for name, metrics in report["models"].items():
        print(
            f"{name} roc_auc={metrics['roc_auc']:.4f} pr_auc={metrics['pr_auc']:.4f} "
            f"ece={metrics['ece']:.4f} lift={metrics['top_decile_lift']:.4f}"
        )


if __name__ == "__main__":
    main()
