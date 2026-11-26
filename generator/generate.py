"""Write a Qualtrics-compatible Customer Satisfaction Survey export."""

from __future__ import annotations

import csv
import json
import random
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from generator.behavior import (
    DIMENSIONS,
    DURATION_SECONDS,
    EXTRA_HOURS,
    LAG_DAYS,
    RECORD_DELAY_SECONDS,
    TIMING_REDRAWS,
    SurveyAnswers,
    Timing,
    build_snapshot,
    compose_response,
    draw_timing,
    earliest_recorded,
    response_seed,
)
from generator.spec import (
    display_path,
    header_rows,
    load_survey_spec,
    resolve_transactions_path,
    source_kind,
)
from generator.transactions import Invoice, build_invoices, format_timestamp, load_lines

MANIFEST_COLUMNS = (
    "response_id",
    "customer_id",
    "invoice",
    "order_date",
    "survey_start",
    "survey_end",
    "recorded_date",
    "feature_cutoff",
    "invoices_in_snapshot",
    "future_invoices_excluded",
    "n_orders",
    "return_pressure",
    "has_credit",
    "net_revenue",
    "focal_revenue",
    "nps",
    "csat",
    "delivery",
    "product_quality",
    "value_for_money",
    "support_quality",
    "website_experience",
    "touchpoint",
    "theme",
    "sentiment",
    "comment_present",
    "seed",
)


class GenerationError(RuntimeError):
    def __init__(self, errors: list[str]):
        self.errors = errors
        super().__init__("\n".join(errors))


@dataclass(frozen=True)
class GeneratedResponse:
    response_id: str
    customer_id: str
    invoice: Invoice
    timing: Timing
    answers: SurveyAnswers
    invoices_in_snapshot: tuple[str, ...]
    future_invoices: tuple[str, ...]
    n_orders: int
    return_pressure: float
    has_credit: bool
    net_revenue: float
    focal_revenue: float
    seed: int


@dataclass(frozen=True)
class Generation:
    responses: tuple[GeneratedResponse, ...]
    about: dict
    survey_path: Path
    manifest_path: Path
    about_path: Path


def sibling_paths(survey_path: Path) -> tuple[Path, Path]:
    return (
        survey_path.with_name(survey_path.stem + "_manifest.csv"),
        survey_path.with_name(survey_path.stem + "_about.json"),
    )


def _customer_sort_key(customer_id: str) -> tuple:
    if customer_id.isdigit():
        return (0, int(customer_id))
    return (1, customer_id)


def _customers(invoices: list[Invoice]) -> dict[str, list[Invoice]]:
    grouped: dict[str, list[Invoice]] = {}
    for invoice in invoices:
        if invoice.customer_id is None:
            continue
        grouped.setdefault(invoice.customer_id, []).append(invoice)
    ordered = sorted(grouped, key=_customer_sort_key)
    for customer_id in ordered:
        grouped[customer_id].sort(key=lambda invoice: (invoice.timestamp, invoice.invoice))
    return {customer_id: grouped[customer_id] for customer_id in ordered}


def _response_id(rng: random.Random) -> str:
    alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"
    return "R_" + "".join(rng.choice(alphabet) for _ in range(15))


def _select_response(
    customer_id: str,
    invoices: list[Invoice],
    master_seed: int,
    selector: random.Random,
    as_of: datetime,
) -> GeneratedResponse | None:
    feasible = [
        invoice
        for invoice in invoices
        if invoice.is_sales and earliest_recorded(invoice.timestamp) <= as_of
    ]
    if not feasible:
        return None

    # One post-purchase survey per customer, on the latest sales invoice that
    # can still be completed by as_of. Timing uses the master stream. Scores
    # use a per-response seed that does not depend on any other invoice.
    invoice = feasible[-1]
    timing: Timing | None = None
    for _ in range(TIMING_REDRAWS):
        candidate = draw_timing(selector, invoice.timestamp)
        if candidate.start > invoice.timestamp and candidate.recorded <= as_of:
            timing = candidate
            break
    if timing is None:
        return None

    snapshot = build_snapshot(invoices, timing.start, invoice)
    answers = compose_response(
        snapshot.features,
        random.Random(response_seed(master_seed, customer_id, invoice.invoice)),
    )
    return GeneratedResponse(
        response_id=_response_id(selector),
        customer_id=customer_id,
        invoice=invoice,
        timing=timing,
        answers=answers,
        invoices_in_snapshot=snapshot.invoices_in_snapshot,
        future_invoices=snapshot.future_invoices,
        n_orders=snapshot.features.n_orders,
        return_pressure=snapshot.features.return_pressure,
        has_credit=snapshot.features.has_credit,
        net_revenue=snapshot.features.net_revenue,
        focal_revenue=snapshot.features.focal_revenue,
        seed=master_seed,
    )


def resolve_as_of(
    invoices: list[Invoice],
    override: datetime | None,
    now: datetime,
) -> datetime:
    if not invoices:
        raise GenerationError(["no transactions loaded"])
    latest = max(invoice.timestamp for invoice in invoices)
    if override is None:
        return min(latest, now)
    if override > now:
        raise GenerationError(["--as-of cannot be later than the current time"])
    return override


def build_responses(
    invoices: list[Invoice],
    master_seed: int,
    as_of: datetime,
    limit: int | None = None,
) -> list[GeneratedResponse]:
    selector = random.Random(master_seed)
    responses: list[GeneratedResponse] = []
    for customer_id, history in _customers(invoices).items():
        if limit is not None and len(responses) >= limit:
            break
        response = _select_response(customer_id, history, master_seed, selector, as_of)
        if response is not None:
            responses.append(response)
    return responses


def _survey_row(spec: dict, response: GeneratedResponse) -> list[str]:
    answers = response.answers
    values = {
        "StartDate": format_timestamp(response.timing.start),
        "EndDate": format_timestamp(response.timing.end),
        "Status": spec["status_value"],
        "IPAddress": "",
        "Progress": spec["progress_value"],
        "Duration (in seconds)": str(response.timing.duration_seconds),
        "Finished": spec["finished_value"],
        "RecordedDate": format_timestamp(response.timing.recorded),
        "ResponseId": response.response_id,
        "RecipientLastName": "",
        "RecipientFirstName": "",
        "RecipientEmail": "",
        "ExternalReference": response.customer_id,
        "LocationLatitude": "",
        "LocationLongitude": "",
        "DistributionChannel": spec["distribution_channel"],
        "UserLanguage": spec["language"],
        "Q1": str(answers.nps),
        "Q2": str(answers.csat),
        "Q3": str(answers.delivery),
        "Q4": str(answers.product_quality),
        "Q5": str(answers.value_for_money),
        "Q6": str(answers.support_quality),
        "Q7": str(answers.website_experience),
        "Q8": answers.touchpoint,
        "Q9": answers.comment,
        "CustomerID": response.customer_id,
        "Invoice": response.invoice.invoice,
        "OrderDate": format_timestamp(response.invoice.timestamp),
        "DataClass": spec["data_class"],
    }
    return [values[column] for column in header_rows(spec)[0]]


def _manifest_row(response: GeneratedResponse) -> dict[str, str]:
    answers = response.answers
    return {
        "response_id": response.response_id,
        "customer_id": response.customer_id,
        "invoice": response.invoice.invoice,
        "order_date": format_timestamp(response.invoice.timestamp),
        "survey_start": format_timestamp(response.timing.start),
        "survey_end": format_timestamp(response.timing.end),
        "recorded_date": format_timestamp(response.timing.recorded),
        "feature_cutoff": format_timestamp(response.timing.start),
        "invoices_in_snapshot": "|".join(response.invoices_in_snapshot),
        "future_invoices_excluded": "|".join(response.future_invoices),
        "n_orders": str(response.n_orders),
        "return_pressure": f"{response.return_pressure:.6f}",
        "has_credit": "1" if response.has_credit else "0",
        "net_revenue": f"{response.net_revenue:.2f}",
        "focal_revenue": f"{response.focal_revenue:.2f}",
        "nps": str(answers.nps),
        "csat": str(answers.csat),
        "delivery": str(answers.delivery),
        "product_quality": str(answers.product_quality),
        "value_for_money": str(answers.value_for_money),
        "support_quality": str(answers.support_quality),
        "website_experience": str(answers.website_experience),
        "touchpoint": answers.touchpoint,
        "theme": answers.theme,
        "sentiment": answers.sentiment,
        "comment_present": "1" if answers.comment else "0",
        "seed": str(response.seed),
    }


def about_document(
    transactions_path: Path,
    master_seed: int,
    as_of: datetime,
    row_count: int,
) -> dict:
    return {
        "project": "CX Insights",
        "phase": "M1",
        "survey_name": "Customer Satisfaction Survey",
        "data_class": "synthetic",
        "seed": master_seed,
        "source_path": display_path(transactions_path),
        "source_kind": source_kind(transactions_path),
        "as_of": format_timestamp(as_of),
        "row_count": row_count,
        "timing": {
            "lag_days_min": LAG_DAYS[0],
            "lag_days_max": LAG_DAYS[1],
            "extra_hours_min": EXTRA_HOURS[0],
            "extra_hours_max": EXTRA_HOURS[1],
            "duration_seconds_min": DURATION_SECONDS[0],
            "duration_seconds_max": DURATION_SECONDS[1],
            "record_delay_seconds_min": RECORD_DELAY_SECONDS[0],
            "record_delay_seconds_max": RECORD_DELAY_SECONDS[1],
        },
        "score_dimensions": list(DIMENSIONS),
        "generator": "generator.generate",
    }


def write_generation(
    responses: list[GeneratedResponse],
    about: dict,
    survey_path: Path,
    manifest_path: Path,
    about_path: Path,
) -> None:
    spec = load_survey_spec()
    survey_path.parent.mkdir(parents=True, exist_ok=True)
    with survey_path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        for row in header_rows(spec):
            writer.writerow(row)
        for response in responses:
            writer.writerow(_survey_row(spec, response))

    with manifest_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=MANIFEST_COLUMNS, lineterminator="\n")
        writer.writeheader()
        for response in responses:
            writer.writerow(_manifest_row(response))

    about_path.write_text(json.dumps(about, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def generate(
    transactions_path: Path | None = None,
    survey_path: Path | None = None,
    manifest_path: Path | None = None,
    about_path: Path | None = None,
    seed: int = 42,
    limit: int | None = None,
    as_of: datetime | None = None,
    now: datetime | None = None,
) -> Generation:
    from generator.spec import INBOX_DIR
    from generator.validate import check_generation

    transactions_path = Path(resolve_transactions_path(transactions_path))
    survey_path = Path(survey_path or (INBOX_DIR / "customer_satisfaction_survey.csv"))
    default_manifest, default_about = sibling_paths(survey_path)
    manifest_path = Path(manifest_path or default_manifest)
    about_path = Path(about_path or default_about)
    now = now or datetime.now()

    lines = load_lines(transactions_path)
    invoices = build_invoices(lines)
    clock = resolve_as_of(invoices, as_of, now)
    responses = build_responses(invoices, seed, clock, limit)
    about = about_document(transactions_path, seed, clock, len(responses))
    errors = check_generation(responses, invoices, about, now)
    if errors:
        raise GenerationError(errors)

    write_generation(responses, about, survey_path, manifest_path, about_path)
    return Generation(
        responses=tuple(responses),
        about=about,
        survey_path=survey_path,
        manifest_path=manifest_path,
        about_path=about_path,
    )
