"""As-of features. Nothing after the cutoff is visible to a feature."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal

from ml.churn.contract import HORIZON_DAYS


@dataclass(frozen=True)
class LineEvent:
    customer_id: str
    invoice: str
    invoice_date: datetime
    quantity: int
    unit_price: Decimal
    is_cancellation: bool


@dataclass(frozen=True)
class SurveyEvent:
    customer_id: str
    survey_at: datetime
    nps: int
    csat: int
    sentiment: str


@dataclass(frozen=True)
class FeatureRow:
    customer_id: str
    as_of: datetime
    recency_days: int
    frequency: int
    monetary_value: Decimal
    cancellation_rate: Decimal
    latest_nps: int | None
    latest_csat: int | None
    detractor_flag: int
    negative_theme_count: int
    churned: int


def build_dataset(
    lines: list[LineEvent],
    surveys: list[SurveyEvent],
    as_of: datetime,
    horizon_days: int = HORIZON_DAYS,
) -> list[FeatureRow]:
    customers = sorted({line.customer_id for line in lines if line.customer_id})
    rows = []
    for customer_id in customers:
        row = customer_features(customer_id, lines, surveys, as_of, horizon_days)
        if row is not None:
            rows.append(row)
    return rows


def customer_features(
    customer_id: str,
    lines: list[LineEvent],
    surveys: list[SurveyEvent],
    as_of: datetime,
    horizon_days: int = HORIZON_DAYS,
) -> FeatureRow | None:
    history = [
        line
        for line in lines
        if line.customer_id == customer_id and line.invoice_date <= as_of
    ]
    purchases = [line for line in history if _is_purchase(line)]
    if not purchases:
        return None
    last_purchase = max(line.invoice_date for line in purchases)
    purchase_invoices = {line.invoice for line in purchases}
    monetary = sum((line.quantity * line.unit_price for line in history), Decimal("0"))
    cancellations = sum(1 for line in history if line.is_cancellation)
    rate = (Decimal(cancellations) / Decimal(len(history))).quantize(Decimal("0.000001"))
    known_surveys = [
        survey
        for survey in surveys
        if survey.customer_id == customer_id and survey.survey_at <= as_of
    ]
    latest_nps = None
    latest_csat = None
    detractor = 0
    if known_surveys:
        latest = max(known_surveys, key=lambda survey: (survey.survey_at, survey.nps))
        latest_nps = latest.nps
        latest_csat = latest.csat
        detractor = 1 if latest.nps <= 6 else 0
    negative_themes = sum(1 for survey in known_surveys if survey.sentiment == "negative")
    horizon_end = as_of + timedelta(days=horizon_days)
    retained = any(
        line.customer_id == customer_id
        and _is_purchase(line)
        and as_of < line.invoice_date <= horizon_end
        for line in lines
    )
    return FeatureRow(
        customer_id=customer_id,
        as_of=as_of,
        recency_days=(as_of.date() - last_purchase.date()).days,
        frequency=len(purchase_invoices),
        monetary_value=monetary.quantize(Decimal("0.01")),
        cancellation_rate=rate,
        latest_nps=latest_nps,
        latest_csat=latest_csat,
        detractor_flag=detractor,
        negative_theme_count=negative_themes,
        churned=0 if retained else 1,
    )


def _is_purchase(line: LineEvent) -> bool:
    return not line.is_cancellation and line.quantity > 0
