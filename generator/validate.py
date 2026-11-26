"""Checks for leakage, score ranges, survey dates, headers, and seeds."""

from __future__ import annotations

import csv
import json
import random
from datetime import datetime
from pathlib import Path

from generator.behavior import (
    DIMENSIONS,
    DURATION_SECONDS,
    MAX_LAG,
    MIN_LAG,
    RECORD_DELAY_SECONDS,
    SurveyAnswers,
    build_snapshot,
    compose_response,
    response_seed,
)
from generator.comments import TEMPLATES
from generator.spec import header_rows, load_survey_spec, touchpoint_choices
from generator.transactions import Invoice, build_invoices, format_timestamp, load_lines, parse_timestamp

# Imported types used only as annotations in check_generation live in generate.
# Importing generate here would cycle, so check_generation accepts that module's
# objects structurally through the fields it reads.


def read_survey(path: Path) -> tuple[list[list[str]], list[dict[str, str]]]:
    """Read a survey export without dropping the Qualtrics header rows."""
    with path.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.reader(handle))
    expected = header_rows()
    if len(rows) < 3:
        raise ValueError("Qualtrics CSV must contain three header rows")
    found = rows[:3]
    if found != expected:
        raise ValueError("Qualtrics header rows do not match the Customer Satisfaction Survey contract")
    field_names = found[0]
    records = []
    for line_number, line in enumerate(rows[3:], start=4):
        if not any(cell.strip() for cell in line):
            continue
        if len(line) != len(field_names):
            raise ValueError(
                f"row {line_number} has {len(line)} columns; the header has {len(field_names)}"
            )
        records.append(dict(zip(field_names, line)))
    return found, records


def read_manifest(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def _customers(invoices: list[Invoice]) -> dict[str, list[Invoice]]:
    grouped: dict[str, list[Invoice]] = {}
    for invoice in invoices:
        if invoice.customer_id is None:
            continue
        grouped.setdefault(invoice.customer_id, []).append(invoice)
    return grouped


def _parse_row_time(value: str, label: str, response_id: str) -> datetime:
    try:
        return parse_timestamp(value)
    except ValueError as exc:
        raise ValueError(f"{response_id}: {label} is not a valid timestamp ({value!r})") from exc


def _score_errors(response_id: str, answers: dict[str, str], spec: dict) -> list[str]:
    errors = []
    questions = {item["field"]: item for item in spec["questions"]}
    for field, question in questions.items():
        raw = answers.get(field, "")
        name = question["name"]
        if question["type"] == "text":
            continue
        if question["type"] == "single_choice":
            if raw not in question["choices"]:
                errors.append(f"{response_id}: {name} {raw!r} is not one of the allowed touchpoints")
            continue
        try:
            value = int(raw)
        except ValueError:
            errors.append(f"{response_id}: {name} {raw!r} is not an integer score")
            continue
        if not question["minimum"] <= value <= question["maximum"]:
            errors.append(
                f"{response_id}: {name} {value} is outside {question['minimum']}–{question['maximum']}"
            )
    return errors


def _split_ids(value: str) -> tuple[str, ...]:
    if not value.strip():
        return ()
    return tuple(part for part in value.split("|") if part)


def check_records(
    survey_rows: list[dict[str, str]],
    manifest_rows: list[dict[str, str]],
    invoices: list[Invoice],
    about: dict,
    now: datetime | None = None,
) -> list[str]:
    """Recompute each response from transactions visible at survey start."""
    spec = load_survey_spec()
    now = now or datetime.now()
    errors: list[str] = []
    touchpoints = set(touchpoint_choices(spec))

    try:
        as_of = parse_timestamp(about["as_of"])
    except (KeyError, ValueError) as exc:
        return [f"run manifest as_of is missing or invalid: {exc}"]
    if as_of > now:
        errors.append("run as_of is later than the current time")

    if len(survey_rows) != len(manifest_rows):
        errors.append(
            f"survey has {len(survey_rows)} responses and the manifest has {len(manifest_rows)}"
        )
    if about.get("row_count") != len(survey_rows):
        errors.append("about.json row_count does not match the survey")
    if about.get("data_class") != "synthetic":
        errors.append("about.json data_class must be synthetic")

    manifest_by_id = {row["response_id"]: row for row in manifest_rows}
    history_by_customer = _customers(invoices)
    seen_ids: set[str] = set()

    for survey in survey_rows:
        response_id = survey.get("ResponseId", "")
        if not response_id or response_id in seen_ids:
            errors.append(f"duplicate or blank ResponseId {response_id!r}")
            continue
        seen_ids.add(response_id)
        manifest = manifest_by_id.get(response_id)
        if manifest is None:
            errors.append(f"{response_id}: missing from the generation manifest")
            continue

        errors.extend(_score_errors(response_id, survey, spec))
        if survey.get("Q8") not in touchpoints:
            errors.append(f"{response_id}: touchpoint is not in the survey contract")
        if survey.get("DataClass") != "synthetic":
            errors.append(f"{response_id}: DataClass must be synthetic")
        if survey.get("Finished") != spec["finished_value"] or survey.get("Progress") != spec["progress_value"]:
            errors.append(f"{response_id}: finished responses must be complete")
        if survey.get("Status") != spec["status_value"]:
            errors.append(f"{response_id}: status must be the normal completed-response code")
        if survey.get("ExternalReference") != survey.get("CustomerID"):
            errors.append(f"{response_id}: ExternalReference must match CustomerID")
        for field in (
            "IPAddress",
            "RecipientLastName",
            "RecipientFirstName",
            "RecipientEmail",
            "LocationLatitude",
            "LocationLongitude",
        ):
            if survey.get(field, "") != "":
                errors.append(f"{response_id}: {field} must stay blank; the generator does not invent identity data")
        if survey.get("DistributionChannel", spec["distribution_channel"]) != spec["distribution_channel"]:
            errors.append(f"{response_id}: distribution channel must be {spec['distribution_channel']}")
        if survey.get("UserLanguage", spec["language"]) != spec["language"]:
            errors.append(f"{response_id}: user language must be {spec['language']}")
        if survey.get("CustomerID") != manifest["customer_id"] or survey.get("Invoice") != manifest["invoice"]:
            errors.append(f"{response_id}: survey linkage does not match the manifest")

        try:
            order_date = _parse_row_time(survey["OrderDate"], "OrderDate", response_id)
            start = _parse_row_time(survey["StartDate"], "StartDate", response_id)
            end = _parse_row_time(survey["EndDate"], "EndDate", response_id)
            recorded = _parse_row_time(survey["RecordedDate"], "RecordedDate", response_id)
            cutoff = _parse_row_time(manifest["feature_cutoff"], "feature_cutoff", response_id)
        except (KeyError, ValueError) as exc:
            errors.append(str(exc))
            continue

        if not order_date < start <= end <= recorded:
            errors.append(f"{response_id}: dates must run order < start <= end <= recorded")
        if recorded > as_of:
            errors.append(f"{response_id}: recorded date is after the simulation as-of")
        if recorded > now or start > now:
            errors.append(f"{response_id}: survey date is in the future")
        lag = start - order_date
        if not MIN_LAG <= lag <= MAX_LAG:
            errors.append(f"{response_id}: survey lag {lag} is outside the generation window")
        try:
            duration = int(survey["Duration (in seconds)"])
        except ValueError:
            errors.append(f"{response_id}: duration is not an integer")
            duration = -1
        if duration != int((end - start).total_seconds()):
            errors.append(f"{response_id}: duration does not match start and end")
        if not DURATION_SECONDS[0] <= duration <= DURATION_SECONDS[1]:
            errors.append(f"{response_id}: duration is outside 45–600 seconds")
        delay = int((recorded - end).total_seconds())
        if not RECORD_DELAY_SECONDS[0] <= delay <= RECORD_DELAY_SECONDS[1]:
            errors.append(f"{response_id}: recorded delay is outside 5–90 seconds")
        if cutoff != start:
            errors.append(f"{response_id}: feature cutoff must equal survey start")
        if format_timestamp(order_date) != manifest["order_date"]:
            errors.append(f"{response_id}: manifest order date does not match the survey")

        customer_id = survey["CustomerID"]
        history = history_by_customer.get(customer_id, [])
        focal = next((invoice for invoice in history if invoice.invoice == survey["Invoice"]), None)
        if focal is None:
            errors.append(f"{response_id}: focal invoice is not in the transaction file")
            continue
        if focal.timestamp != order_date:
            errors.append(f"{response_id}: OrderDate does not match the transaction timestamp")
        if not focal.is_sales:
            errors.append(f"{response_id}: focal invoice is not a sales invoice")

        snapshot = build_snapshot(history, start, focal)
        if tuple(snapshot.invoices_in_snapshot) != _split_ids(manifest["invoices_in_snapshot"]):
            errors.append(f"{response_id}: snapshot invoices do not match a recomputed cutoff")
        if tuple(snapshot.future_invoices) != _split_ids(manifest["future_invoices_excluded"]):
            errors.append(f"{response_id}: future invoices were not excluded cleanly")
        for invoice in history:
            if invoice.timestamp > start and invoice.invoice in snapshot.invoices_in_snapshot:
                errors.append(f"{response_id}: invoice {invoice.invoice} leaks from after survey start")
            if invoice.timestamp <= start and invoice.invoice not in snapshot.invoices_in_snapshot:
                errors.append(f"{response_id}: invoice {invoice.invoice} was visible but dropped")

        features = snapshot.features
        if int(manifest["n_orders"]) != features.n_orders:
            errors.append(f"{response_id}: n_orders does not match the visible history")
        if abs(float(manifest["return_pressure"]) - features.return_pressure) > 1e-6:
            errors.append(f"{response_id}: return_pressure does not match the visible history")
        if (manifest["has_credit"] == "1") != features.has_credit:
            errors.append(f"{response_id}: has_credit does not match the visible history")
        if abs(float(manifest["net_revenue"]) - features.net_revenue) > 0.01:
            errors.append(f"{response_id}: net_revenue includes data outside the cutoff")

        replay = compose_response(
            features,
            random.Random(response_seed(int(manifest["seed"]), customer_id, focal.invoice)),
        )
        if str(replay.nps) != survey["Q1"] or str(replay.csat) != survey["Q2"]:
            errors.append(f"{response_id}: NPS or CSAT does not replay from the visible snapshot")
        replay_scores = {
            "Q3": replay.delivery,
            "Q4": replay.product_quality,
            "Q5": replay.value_for_money,
            "Q6": replay.support_quality,
            "Q7": replay.website_experience,
        }
        for field, value in replay_scores.items():
            if survey[field] != str(value):
                errors.append(f"{response_id}: {field} does not replay from the visible snapshot")
        if survey["Q8"] != replay.touchpoint or survey["Q9"] != replay.comment:
            errors.append(f"{response_id}: touchpoint or comment does not replay from the seeded theme")
        if manifest["theme"] != replay.theme or manifest["sentiment"] != replay.sentiment:
            errors.append(f"{response_id}: theme or sentiment seed does not match the scores")
        if replay.comment and replay.comment not in TEMPLATES[replay.theme][replay.sentiment]:
            errors.append(f"{response_id}: comment is not in the seeded theme and sentiment bank")
        if (manifest["comment_present"] == "1") != bool(replay.comment):
            errors.append(f"{response_id}: comment_present flag does not match the comment")
        for name in DIMENSIONS:
            value = int(survey[{"delivery": "Q3", "product_quality": "Q4", "value_for_money": "Q5", "support_quality": "Q6", "website_experience": "Q7"}[name]])
            if not 1 <= value <= 5:
                errors.append(f"{response_id}: {name} is outside 1–5")

    return errors


def check_generation(responses: list, invoices: list[Invoice], about: dict, now: datetime) -> list[str]:
    """Check in-memory responses with the same rules as the written files."""
    spec = load_survey_spec()
    survey_rows = []
    manifest_rows = []
    for response in responses:
        answers: SurveyAnswers = response.answers
        survey_rows.append(
            {
                "ResponseId": response.response_id,
                "CustomerID": response.customer_id,
                "Invoice": response.invoice.invoice,
                "ExternalReference": response.customer_id,
                "OrderDate": format_timestamp(response.invoice.timestamp),
                "StartDate": format_timestamp(response.timing.start),
                "EndDate": format_timestamp(response.timing.end),
                "RecordedDate": format_timestamp(response.timing.recorded),
                "Duration (in seconds)": str(response.timing.duration_seconds),
                "Finished": spec["finished_value"],
                "Progress": spec["progress_value"],
                "Status": spec["status_value"],
                "DataClass": spec["data_class"],
                "Q1": str(answers.nps),
                "Q2": str(answers.csat),
                "Q3": str(answers.delivery),
                "Q4": str(answers.product_quality),
                "Q5": str(answers.value_for_money),
                "Q6": str(answers.support_quality),
                "Q7": str(answers.website_experience),
                "Q8": answers.touchpoint,
                "Q9": answers.comment,
            }
        )
        manifest_rows.append(
            {
                "response_id": response.response_id,
                "customer_id": response.customer_id,
                "invoice": response.invoice.invoice,
                "order_date": format_timestamp(response.invoice.timestamp),
                "feature_cutoff": format_timestamp(response.timing.start),
                "invoices_in_snapshot": "|".join(response.invoices_in_snapshot),
                "future_invoices_excluded": "|".join(response.future_invoices),
                "n_orders": str(response.n_orders),
                "return_pressure": f"{response.return_pressure:.6f}",
                "has_credit": "1" if response.has_credit else "0",
                "net_revenue": f"{response.net_revenue:.2f}",
                "theme": answers.theme,
                "sentiment": answers.sentiment,
                "comment_present": "1" if answers.comment else "0",
                "seed": str(response.seed),
            }
        )
    return check_records(survey_rows, manifest_rows, invoices, about, now)


def validate_files(
    survey_path: Path,
    manifest_path: Path,
    transactions_path: Path,
    about_path: Path,
    now: datetime | None = None,
) -> list[str]:
    try:
        _, survey_rows = read_survey(survey_path)
    except ValueError as exc:
        return [str(exc)]
    manifest_rows = read_manifest(manifest_path)
    about = json.loads(about_path.read_text(encoding="utf-8"))
    invoices = build_invoices(load_lines(transactions_path))
    return check_records(survey_rows, manifest_rows, invoices, about, now)


def main(argv: list[str] | None = None) -> int:
    import argparse

    from generator.spec import INBOX_DIR

    parser = argparse.ArgumentParser(description="Validate a generated Customer Satisfaction Survey export.")
    parser.add_argument("--survey", type=Path, default=INBOX_DIR / "customer_satisfaction_survey.csv")
    parser.add_argument("--manifest", type=Path, default=None)
    parser.add_argument("--about", type=Path, default=None)
    parser.add_argument("--transactions", type=Path, default=None)
    args = parser.parse_args(argv)
    from generator.generate import sibling_paths
    from generator.spec import resolve_transactions_path

    manifest, about = sibling_paths(args.survey)
    errors = validate_files(
        args.survey,
        args.manifest or manifest,
        resolve_transactions_path(args.transactions),
        args.about or about,
    )
    if errors:
        for error in errors:
            print(error)
        return 1
    print(f"Valid survey export: {args.survey}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
