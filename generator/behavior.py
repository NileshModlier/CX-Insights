"""Behavior snapshots and the deterministic scoring rule.

A response may use a transaction only when that invoice timestamp is on or
before the survey start. The focal invoice itself is always earlier than
the survey start. Scores are a fixed function of that snapshot plus a
small seeded jitter. This is a synthetic-data rule, not a trained model.
"""

from __future__ import annotations

import hashlib
import math
import random
from dataclasses import dataclass
from datetime import datetime, timedelta

from generator.comments import TEMPLATES
from generator.transactions import Invoice

DIMENSIONS = (
    "delivery",
    "product_quality",
    "value_for_money",
    "support_quality",
    "website_experience",
)

THEME_BY_DIMENSION = {
    "delivery": "delivery",
    "product_quality": "product_quality",
    "value_for_money": "value_for_money",
    "support_quality": "support",
    "website_experience": "website",
}

TOUCHPOINT_BY_THEME = {
    "delivery": "Delivery",
    "product_quality": "Product unpacking",
    "value_for_money": "Website",
    "support": "Customer support",
    "website": "Website",
    "loyalty": "Post-purchase email",
}

COMMENT_PROBABILITY = {
    "negative": 0.75,
    "neutral": 0.45,
    "positive": 0.55,
}

JITTER = 0.02
HIGH_FOCAL_REVENUE = 250.0

LAG_DAYS = (2, 12)
EXTRA_HOURS = (1, 6)
EXTRA_MINUTES = (0, 15, 30, 45)
DURATION_SECONDS = (45, 600)
RECORD_DELAY_SECONDS = (5, 90)
TIMING_REDRAWS = 8

MIN_LAG = timedelta(days=LAG_DAYS[0], hours=EXTRA_HOURS[0], minutes=min(EXTRA_MINUTES))
MAX_LAG = timedelta(days=LAG_DAYS[1], hours=EXTRA_HOURS[1], minutes=max(EXTRA_MINUTES))


@dataclass(frozen=True)
class Features:
    n_orders: int
    return_pressure: float
    has_credit: bool
    net_revenue: float
    focal_revenue: float


@dataclass(frozen=True)
class Snapshot:
    cutoff: datetime
    features: Features
    invoices_in_snapshot: tuple[str, ...]
    future_invoices: tuple[str, ...]


@dataclass(frozen=True)
class Timing:
    start: datetime
    end: datetime
    recorded: datetime
    duration_seconds: int
    record_delay_seconds: int


@dataclass(frozen=True)
class SurveyAnswers:
    nps: int
    csat: int
    delivery: int
    product_quality: int
    value_for_money: int
    support_quality: int
    website_experience: int
    touchpoint: str
    theme: str
    sentiment: str
    comment: str

    def as_dict(self) -> dict[str, int]:
        return {
            "delivery": self.delivery,
            "product_quality": self.product_quality,
            "value_for_money": self.value_for_money,
            "support_quality": self.support_quality,
            "website_experience": self.website_experience,
        }


def response_seed(master_seed: int, customer_id: str, invoice: str) -> int:
    """Seed that depends only on the response identity, not on later invoices."""
    digest = hashlib.sha256(f"{master_seed}|{customer_id}|{invoice}".encode("utf-8")).hexdigest()
    return int(digest[:8], 16)


def _clip01(value: float) -> float:
    return max(0.0, min(1.0, value))


def _half_up(value: float) -> int:
    return int(math.floor(value + 0.5))


def to_nps(index: float) -> int:
    scaled = _clip01(index) * 10.0
    return min(10, max(0, _half_up(scaled)))


def to_five(index: float) -> int:
    scaled = 1.0 + _clip01(index) * 4.0
    return min(5, max(1, _half_up(scaled)))


def credit_quantity(invoice: Invoice) -> int:
    total = 0
    cancellation = invoice.invoice.upper().startswith("C")
    for line in invoice.lines:
        if line.quantity < 0:
            total += -line.quantity
        elif cancellation and line.quantity > 0:
            total += line.quantity
    return total


def sales_quantity(invoice: Invoice) -> int:
    if invoice.invoice.upper().startswith("C"):
        return 0
    return sum(line.quantity for line in invoice.lines if line.quantity > 0)


def line_revenue(invoice: Invoice) -> float:
    return sum(line.quantity * line.price for line in invoice.lines)


def focal_gross_revenue(invoice: Invoice) -> float:
    if invoice.invoice.upper().startswith("C"):
        return 0.0
    return sum(line.quantity * line.price for line in invoice.lines if line.quantity > 0 and line.price > 0)


def build_snapshot(invoices: list[Invoice], cutoff: datetime, focal: Invoice) -> Snapshot:
    """Features visible at `cutoff`.

    `invoices` is the full history for one customer. Anything timestamped
    after `cutoff` is listed as future and is not part of the features.
    """
    if focal.timestamp > cutoff:
        raise ValueError("focal invoice is after the feature cutoff")

    visible = [invoice for invoice in invoices if invoice.timestamp <= cutoff]
    future = [invoice for invoice in invoices if invoice.timestamp > cutoff]
    if focal.invoice not in {invoice.invoice for invoice in visible}:
        raise ValueError("focal invoice is not visible at the feature cutoff")

    sales_invoices = [invoice for invoice in visible if invoice.is_sales]
    sales_qty = sum(sales_quantity(invoice) for invoice in visible)
    credit_qty = sum(credit_quantity(invoice) for invoice in visible)
    has_credit = credit_qty > 0
    if sales_qty <= 0:
        return_pressure = 1.0 if has_credit else 0.0
    else:
        return_pressure = credit_qty / sales_qty

    features = Features(
        n_orders=len(sales_invoices),
        return_pressure=return_pressure,
        has_credit=has_credit,
        net_revenue=sum(line_revenue(invoice) for invoice in visible),
        focal_revenue=focal_gross_revenue(focal),
    )
    return Snapshot(
        cutoff=cutoff,
        features=features,
        invoices_in_snapshot=tuple(invoice.invoice for invoice in sorted(visible, key=_invoice_key)),
        future_invoices=tuple(invoice.invoice for invoice in sorted(future, key=_invoice_key)),
    )


def _invoice_key(invoice: Invoice) -> tuple[datetime, str]:
    return (invoice.timestamp, invoice.invoice)


def structural_indexes(features: Features) -> dict[str, float]:
    """Map purchase history to a 0–1 index per survey dimension.

    Repeat purchasing lifts the base. Cancellations and negative quantities
    that are already visible lower delivery, product quality, and support.
    A large focal order lowers value for money. Country is not an input.
    """
    base = 0.80
    if features.n_orders >= 2:
        base += 0.05
    if features.n_orders >= 5:
        base += 0.03
    base -= min(0.40, features.return_pressure * 0.50)
    if features.net_revenue < 0:
        base -= 0.10
    base = _clip01(base)

    credit_penalty = 0.12 if features.has_credit else 0.0
    return {
        "delivery": _clip01(base - min(0.30, features.return_pressure * 0.35) - credit_penalty),
        "product_quality": _clip01(base - min(0.40, features.return_pressure * 0.45)),
        "value_for_money": _clip01(base - (0.08 if features.focal_revenue > HIGH_FOCAL_REVENUE else 0.0)),
        "support_quality": _clip01(base - (0.22 if features.has_credit else 0.0)),
        "website_experience": _clip01(0.72 * base + 0.18),
    }


def sentiment_from_nps(nps: int) -> str:
    if nps <= 6:
        return "negative"
    if nps <= 8:
        return "neutral"
    return "positive"


def theme_from_scores(nps: int, scores: dict[str, int]) -> str:
    """Pick the seeded theme from the integer scores.

    A dimension is the theme only when it is strictly weaker than another.
    A complete tie has no standout experience, so the theme is loyalty.
    Promoters whose ratings are all at least 4 are loyalty as well, even
    when one rating is a step below the others.
    """
    if nps >= 9 and all(scores[name] >= 4 for name in DIMENSIONS):
        return "loyalty"
    weakest = min(scores[name] for name in DIMENSIONS)
    tied = [name for name in DIMENSIONS if scores[name] == weakest]
    if len(tied) == len(DIMENSIONS):
        return "loyalty"
    return THEME_BY_DIMENSION[tied[0]]


def compose_response(features: Features, rng: random.Random) -> SurveyAnswers:
    """Draw jitter, then scores, theme, sentiment, and an optional comment.

    The random stream order is part of the contract. Validation replays it
    from the response seed.
    """
    indexes = structural_indexes(features)
    jittered = {
        name: _clip01(indexes[name] + rng.uniform(-JITTER, JITTER))
        for name in DIMENSIONS
    }
    # NPS and CSAT use the unweighted mean of the five experience indexes
    # after jitter, so the headline scores stay tied to the same snapshot.
    overall = sum(jittered.values()) / len(DIMENSIONS)
    scores = {name: to_five(jittered[name]) for name in DIMENSIONS}
    nps = to_nps(overall)
    theme = theme_from_scores(nps, scores)
    sentiment = sentiment_from_nps(nps)
    comment = ""
    if rng.random() < COMMENT_PROBABILITY[sentiment]:
        bank = TEMPLATES[theme][sentiment]
        comment = bank[rng.randrange(len(bank))]
    return SurveyAnswers(
        nps=nps,
        csat=to_five(overall),
        delivery=scores["delivery"],
        product_quality=scores["product_quality"],
        value_for_money=scores["value_for_money"],
        support_quality=scores["support_quality"],
        website_experience=scores["website_experience"],
        touchpoint=TOUCHPOINT_BY_THEME[theme],
        theme=theme,
        sentiment=sentiment,
        comment=comment,
    )


def draw_timing(rng: random.Random, invoice_timestamp: datetime) -> Timing:
    lag_days = rng.randint(LAG_DAYS[0], LAG_DAYS[1])
    extra_hours = rng.randint(EXTRA_HOURS[0], EXTRA_HOURS[1])
    extra_minutes = rng.choice(EXTRA_MINUTES)
    duration = rng.randint(DURATION_SECONDS[0], DURATION_SECONDS[1])
    delay = rng.randint(RECORD_DELAY_SECONDS[0], RECORD_DELAY_SECONDS[1])
    start = invoice_timestamp + timedelta(days=lag_days, hours=extra_hours, minutes=extra_minutes)
    end = start + timedelta(seconds=duration)
    recorded = end + timedelta(seconds=delay)
    return Timing(
        start=start,
        end=end,
        recorded=recorded,
        duration_seconds=duration,
        record_delay_seconds=delay,
    )


def earliest_recorded(invoice_timestamp: datetime) -> datetime:
    return (
        invoice_timestamp
        + MIN_LAG
        + timedelta(seconds=DURATION_SECONDS[0] + RECORD_DELAY_SECONDS[0])
    )
