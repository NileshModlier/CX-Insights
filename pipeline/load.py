"""File loader with checksums, watermarks, and row-level duplicate prevention.

A file whose bytes were already loaded is skipped. A new file that repeats
lines or response ids inserts only the unseen business keys. The watermark
recorded on a successful load is the latest business timestamp in that file.
"""

from __future__ import annotations

import csv
import hashlib
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from generator.transactions import Line, load_lines, parse_timestamp
from generator.validate import read_survey
from ml.churn.contract import MODEL_NAMES
from ml.themes.schema import THEMES, REVIEW_REASONS, REVIEW_STATUSES
from pipeline.db import (
    ChurnScore,
    CommentClassification,
    LoadLog,
    SurveyManifest,
    SurveyResponse,
    TransactionLine,
    ensure_landing,
)

BATCH_SIZE = 2000


@dataclass(frozen=True)
class LoadResult:
    source_name: str
    status: str
    file_name: str
    checksum: str
    rows_read: int
    rows_inserted: int
    rows_skipped: int
    watermark: datetime | None
    load_id: int | None


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def line_hash(line: Line, occurrence: int) -> str:
    """Stable identity for one invoice line, including repeats inside a file.

    The occurrence is the 1-based count of this exact business tuple in the
    file. The same tuple in a later file gets the same hash and is skipped.
    """
    payload = "|".join(
        (
            line.invoice,
            line.stock_code,
            str(line.quantity),
            f"{line.price:.6f}",
            line.invoice_date.strftime("%Y-%m-%d %H:%M:%S"),
            line.customer_id or "",
            line.country.strip(),
            str(occurrence),
        )
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def high_watermark(engine, source_name: str) -> datetime | None:
    with Session(engine) as session:
        return session.scalar(
            select(func.max(LoadLog.watermark_value)).where(
                LoadLog.source_name == source_name,
                LoadLog.status == "loaded",
            )
        )


def load_transactions(engine, path: Path) -> LoadResult:
    lines = None

    def read():
        nonlocal lines
        lines = load_lines(path)
        return len(lines)

    def rows(load_id: int) -> list[dict]:
        assert lines is not None
        seen: Counter[tuple] = Counter()
        payload = []
        for line in lines:
            identity = _line_identity(line)
            seen[identity] += 1
            payload.append(
                {
                    "line_hash": line_hash(line, seen[identity]),
                    "load_id": load_id,
                    "invoice": line.invoice,
                    "stock_code": line.stock_code,
                    "description": line.description,
                    "quantity": line.quantity,
                    "invoice_date": line.invoice_date,
                    "price": Decimal(f"{line.price:.6f}"),
                    "customer_id": line.customer_id,
                    "country": line.country.strip(),
                }
            )
        return payload

    def watermark() -> datetime | None:
        assert lines is not None
        if not lines:
            return None
        return max(line.invoice_date for line in lines)

    return _load_file(
        engine,
        source_name="transactions",
        path=path,
        model=TransactionLine,
        conflict_keys=["line_hash"],
        read_count=read,
        build_rows=rows,
        file_watermark=watermark,
    )


def load_survey(engine, path: Path) -> LoadResult:
    records: list[dict[str, str]] = []

    def read() -> int:
        _header, parsed = read_survey(path)
        records.extend(parsed)
        return len(records)

    def rows(load_id: int) -> list[dict]:
        return [_survey_row(record, load_id) for record in records]

    def watermark() -> datetime | None:
        if not records:
            return None
        return max(parse_timestamp(record["RecordedDate"]) for record in records)

    return _load_file(
        engine,
        source_name="survey",
        path=path,
        model=SurveyResponse,
        conflict_keys=["response_id"],
        read_count=read,
        build_rows=rows,
        file_watermark=watermark,
    )


def load_manifest(engine, path: Path) -> LoadResult:
    records: list[dict[str, str]] = []

    def read() -> int:
        with path.open(encoding="utf-8-sig", newline="") as handle:
            records.extend(list(csv.DictReader(handle)))
        return len(records)

    def rows(load_id: int) -> list[dict]:
        return [_manifest_row(record, load_id) for record in records]

    def watermark() -> datetime | None:
        if not records:
            return None
        return max(parse_timestamp(record["recorded_date"]) for record in records)

    return _load_file(
        engine,
        source_name="manifest",
        path=path,
        model=SurveyManifest,
        conflict_keys=["response_id"],
        read_count=read,
        build_rows=rows,
        file_watermark=watermark,
    )


def _line_identity(line: Line) -> tuple:
    return (
        line.invoice,
        line.stock_code,
        line.quantity,
        f"{line.price:.6f}",
        line.invoice_date.strftime("%Y-%m-%d %H:%M:%S"),
        line.customer_id or "",
        line.country.strip(),
    )


def _survey_row(record: dict[str, str], load_id: int) -> dict:
    return {
        "response_id": record["ResponseId"],
        "load_id": load_id,
        "customer_id": record["CustomerID"] or None,
        "invoice": record["Invoice"] or None,
        "order_date": _optional_time(record["OrderDate"]),
        "start_date": parse_timestamp(record["StartDate"]),
        "end_date": parse_timestamp(record["EndDate"]),
        "recorded_date": parse_timestamp(record["RecordedDate"]),
        "nps": int(record["Q1"]),
        "csat": int(record["Q2"]),
        "delivery_rating": int(record["Q3"]),
        "product_quality": int(record["Q4"]),
        "value_for_money": int(record["Q5"]),
        "support_quality": int(record["Q6"]),
        "website_experience": int(record["Q7"]),
        "touchpoint": record["Q8"],
        "comment_text": record["Q9"],
        "distribution_channel": record["DistributionChannel"],
        "user_language": record["UserLanguage"],
        "duration_seconds": int(record["Duration (in seconds)"]),
        "data_class": record["DataClass"],
    }


def _manifest_row(record: dict[str, str], load_id: int) -> dict:
    return {
        "response_id": record["response_id"],
        "load_id": load_id,
        "customer_id": record["customer_id"],
        "invoice": record["invoice"],
        "theme": record["theme"],
        "sentiment": record["sentiment"],
        "comment_present": record["comment_present"] in {"1", "true", "True"},
        "feature_cutoff": parse_timestamp(record["feature_cutoff"]),
        "future_invoices_excluded": record.get("future_invoices_excluded", ""),
        "seed": int(record["seed"]),
    }


def load_classifications(engine, path: Path) -> LoadResult:
    records = None

    def read():
        nonlocal records
        with path.open(encoding="utf-8-sig", newline="") as handle:
            records = list(csv.DictReader(handle))
        return len(records)

    def rows(load_id: int) -> list[dict]:
        assert records is not None
        return [_classification_row(record, load_id) for record in records]

    def watermark():
        return None

    return _load_file(
        engine,
        source_name="classifications",
        path=path,
        model=CommentClassification,
        conflict_keys=["response_id"],
        read_count=read,
        build_rows=rows,
        file_watermark=watermark,
    )


def _classification_row(record: dict[str, str], load_id: int) -> dict:
    response_id = record["response_id"].strip()
    theme_code = _blank(record.get("theme_code"))
    review_status = record["review_status"].strip()
    review_reason = _blank(record.get("review_reason"))
    prompt_a_theme = _blank(record.get("prompt_a_theme"))
    prompt_b_theme = _blank(record.get("prompt_b_theme"))
    if theme_code is not None and theme_code not in THEMES:
        raise ValueError(f"{response_id}: theme_code must be one of {', '.join(THEMES)}")
    if review_status not in REVIEW_STATUSES:
        raise ValueError(f"{response_id}: review_status must be one of {', '.join(REVIEW_STATUSES)}")
    if review_reason is not None and review_reason not in REVIEW_REASONS:
        raise ValueError(f"{response_id}: review_reason must be one of {', '.join(REVIEW_REASONS)}")
    for name, value in (("prompt_a_theme", prompt_a_theme), ("prompt_b_theme", prompt_b_theme)):
        if value is not None and value not in THEMES:
            raise ValueError(f"{response_id}: {name} must be one of {', '.join(THEMES)}")
    return {
        "response_id": response_id,
        "load_id": load_id,
        "theme_code": theme_code,
        "confidence": _required_decimal(record.get("confidence"), response_id, "confidence"),
        "review_status": review_status,
        "review_reason": review_reason,
        "prompt_a_theme": prompt_a_theme,
        "prompt_b_theme": prompt_b_theme,
        "prompt_a_confidence": _optional_decimal(record.get("prompt_a_confidence")),
        "prompt_b_confidence": _optional_decimal(record.get("prompt_b_confidence")),
        "model_name": record["model_name"].strip(),
    }


def _blank(value: str | None) -> str | None:
    if value is None:
        return None
    text = value.strip()
    return text or None


def _optional_decimal(value: str | None) -> Decimal | None:
    text = _blank(value)
    if text is None:
        return None
    return Decimal(text)


def _required_decimal(value: str | None, response_id: str, field: str) -> Decimal:
    number = _optional_decimal(value)
    if number is None:
        raise ValueError(f"{response_id}: {field} is required")
    return number


def load_churn_scores(engine, path: Path) -> LoadResult:
    records = None

    def read():
        nonlocal records
        with path.open(encoding="utf-8-sig", newline="") as handle:
            records = list(csv.DictReader(handle))
        return len(records)

    def rows(load_id: int) -> list[dict]:
        assert records is not None
        return [_churn_row(record, load_id) for record in records]

    def watermark():
        dates = [parse_timestamp(record["score_date"]) for record in records or []]
        return max(dates) if dates else None

    return _load_file(
        engine,
        source_name="churn_scores",
        path=path,
        model=ChurnScore,
        conflict_keys=["customer_id", "score_date", "model_name"],
        read_count=read,
        build_rows=rows,
        file_watermark=watermark,
    )


def _churn_row(record: dict[str, str], load_id: int) -> dict:
    customer_id = record["customer_id"].strip()
    model_name = record["model_name"].strip()
    if model_name not in MODEL_NAMES:
        raise ValueError(f"{customer_id}: model_name must be one of {', '.join(MODEL_NAMES)}")
    probability = Decimal(record["churn_probability"].strip())
    if probability < 0 or probability > 1:
        raise ValueError(f"{customer_id}: churn_probability must be between 0 and 1")
    return {
        "customer_id": customer_id,
        "score_date": parse_timestamp(record["score_date"]),
        "model_name": model_name,
        "load_id": load_id,
        "recency_days": int(record["recency_days"]),
        "frequency": int(record["frequency"]),
        "monetary_value": Decimal(record["monetary_value"].strip()),
        "cancellation_rate": Decimal(record["cancellation_rate"].strip()),
        "latest_nps": _optional_int(record.get("latest_nps")),
        "latest_csat": _optional_int(record.get("latest_csat")),
        "detractor_flag": int(record["detractor_flag"]),
        "negative_theme_count": int(record["negative_theme_count"]),
        "churn_probability": probability,
    }


def _optional_int(value: str | None) -> int | None:
    text = _blank(value)
    if text is None:
        return None
    return int(text)


def _optional_time(value: str) -> datetime | None:
    if not value.strip():
        return None
    return parse_timestamp(value)


def _already_loaded(session: Session, source_name: str, checksum: str) -> bool:
    existing = session.scalar(
        select(LoadLog.load_id)
        .where(
            LoadLog.source_name == source_name,
            LoadLog.file_checksum == checksum,
            LoadLog.status == "loaded",
        )
        .limit(1)
    )
    return existing is not None


def _insert_new(session: Session, model, rows: list[dict], conflict_keys: list[str]) -> int:
    if not rows:
        return 0
    before = session.scalar(select(func.count()).select_from(model)) or 0
    for start in range(0, len(rows), BATCH_SIZE):
        chunk = rows[start : start + BATCH_SIZE]
        statement = insert(model).values(chunk)
        session.execute(statement.on_conflict_do_nothing(index_elements=conflict_keys))
    after = session.scalar(select(func.count()).select_from(model)) or 0
    return int(after - before)


def _load_file(
    engine,
    source_name: str,
    path: Path,
    model,
    conflict_keys: list[str],
    read_count,
    build_rows,
    file_watermark,
) -> LoadResult:
    ensure_landing(engine)
    path = Path(path)
    checksum = sha256_file(path)
    started = datetime.now(timezone.utc)
    with Session(engine) as session, session.begin():
        if _already_loaded(session, source_name, checksum):
            log = LoadLog(
                source_name=source_name,
                file_name=path.name,
                file_checksum=checksum,
                status="skipped_duplicate",
                rows_read=0,
                rows_inserted=0,
                rows_skipped=0,
                watermark_value=None,
                started_at=started,
                finished_at=datetime.now(timezone.utc),
                message="checksum already loaded",
            )
            session.add(log)
            session.flush()
            return LoadResult(
                source_name=source_name,
                status="skipped_duplicate",
                file_name=path.name,
                checksum=checksum,
                rows_read=0,
                rows_inserted=0,
                rows_skipped=0,
                watermark=None,
                load_id=log.load_id,
            )

        rows_read = read_count()
        log = LoadLog(
            source_name=source_name,
            file_name=path.name,
            file_checksum=checksum,
            status="loaded",
            rows_read=rows_read,
            rows_inserted=0,
            rows_skipped=0,
            watermark_value=file_watermark(),
            started_at=started,
            finished_at=None,
            message=None,
        )
        session.add(log)
        session.flush()
        rows = build_rows(log.load_id)
        inserted = _insert_new(session, model, rows, conflict_keys)
        log.rows_inserted = inserted
        log.rows_skipped = rows_read - inserted
        log.finished_at = datetime.now(timezone.utc)
        return LoadResult(
            source_name=source_name,
            status="loaded",
            file_name=path.name,
            checksum=checksum,
            rows_read=rows_read,
            rows_inserted=inserted,
            rows_skipped=rows_read - inserted,
            watermark=log.watermark_value,
            load_id=log.load_id,
        )
