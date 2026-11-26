"""Seeded purchase and survey panel for the temporal churn split.

The checked-in retail fixture has five customers. That is too small for a
later-period test. This panel uses the same line and survey fields, and the
label is whether a purchase actually falls inside the future window.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal

import numpy as np

from ml.churn.features import LineEvent, SurveyEvent

PANEL_START = datetime(2009, 1, 1)
PANEL_END = datetime(2011, 4, 30, 23, 59, 59)


def generate_panel(seed: int = 42, customers: int = 640) -> tuple[list[LineEvent], list[SurveyEvent]]:
    rng = np.random.default_rng(seed)
    lines: list[LineEvent] = []
    surveys: list[SurveyEvent] = []
    for index in range(customers):
        customer_id = f"C{index:04d}"
        steady = bool(rng.random() < 0.58)
        gap = float(np.clip(rng.lognormal(3.35 if steady else 3.7, 0.28), 16, 75))
        start = PANEL_START + timedelta(days=int(rng.integers(0, 360)))
        if steady:
            stop = PANEL_END
        else:
            stop = start + timedelta(days=int(rng.integers(150, 640)))
        when = start
        sequence = 0
        previous = None
        while when <= stop and when <= PANEL_END:
            sequence += 1
            invoice = f"{customer_id}-{sequence}"
            quantity = int(rng.integers(1, 13))
            price = (Decimal(int(rng.integers(150, 2500))) / Decimal(100)).quantize(Decimal("0.01"))
            lines.append(
                LineEvent(
                    customer_id=customer_id,
                    invoice=invoice,
                    invoice_date=when,
                    quantity=quantity,
                    unit_price=price,
                    is_cancellation=False,
                )
            )
            if previous is not None and rng.random() < 0.1:
                credit_at = when + timedelta(days=int(rng.integers(2, 8)))
                if credit_at <= PANEL_END:
                    lines.append(
                        LineEvent(
                            customer_id=customer_id,
                            invoice=f"C{invoice}",
                            invoice_date=credit_at,
                            quantity=-quantity,
                            unit_price=price,
                            is_cancellation=True,
                        )
                    )
            if rng.random() < 0.4:
                survey_at = when + timedelta(days=int(rng.integers(5, 16)))
                if survey_at <= PANEL_END:
                    surveys.append(_survey(rng, customer_id, survey_at, previous, when))
            previous = when
            step = max(10, int(rng.exponential(gap)))
            if rng.random() < 0.16:
                step += int(rng.integers(40, 130))
            when = when + timedelta(days=step)
        if not steady and stop < PANEL_END and rng.random() < 0.22:
            revival = stop + timedelta(days=int(rng.integers(15, 120)))
            if PANEL_START < revival <= PANEL_END:
                sequence += 1
                lines.append(
                    LineEvent(
                        customer_id=customer_id,
                        invoice=f"{customer_id}-{sequence}",
                        invoice_date=revival,
                        quantity=int(rng.integers(1, 8)),
                        unit_price=(Decimal(int(rng.integers(200, 1800))) / Decimal(100)).quantize(Decimal("0.01")),
                        is_cancellation=False,
                    )
                )
    return lines, surveys


def _survey(rng: np.random.Generator, customer_id: str, survey_at: datetime, previous: datetime | None, purchase_at: datetime) -> SurveyEvent:
    gap_days = 0 if previous is None else (purchase_at.date() - previous.date()).days
    nps = 8
    if gap_days > 70:
        nps -= 3
    nps += int(rng.integers(-1, 2))
    nps = int(np.clip(nps, 0, 10))
    csat = int(np.clip(round(nps / 2) or 1, 1, 5))
    if nps <= 6:
        sentiment = "negative"
    elif nps <= 8:
        sentiment = "neutral"
    else:
        sentiment = "positive"
    return SurveyEvent(
        customer_id=customer_id,
        survey_at=survey_at,
        nps=nps,
        csat=csat,
        sentiment=sentiment,
    )
