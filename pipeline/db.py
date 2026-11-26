"""Landing tables written by the Python loader.

dbt reads these tables. It does not create them. load_log lives in ops so
a model rebuild cannot drop the checksum history.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class LoadLog(Base):
    __tablename__ = "load_log"
    __table_args__ = (
        Index(
            "uq_load_log_loaded_checksum",
            "source_name",
            "file_checksum",
            unique=True,
            postgresql_where=text("status = 'loaded'"),
        ),
        {"schema": "ops"},
    )

    load_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    source_name: Mapped[str] = mapped_column(String(32))
    file_name: Mapped[str] = mapped_column(Text)
    file_checksum: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(32))
    rows_read: Mapped[int] = mapped_column(Integer, default=0)
    rows_inserted: Mapped[int] = mapped_column(Integer, default=0)
    rows_skipped: Mapped[int] = mapped_column(Integer, default=0)
    watermark_value: Mapped[datetime | None] = mapped_column(DateTime(timezone=False))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    message: Mapped[str | None] = mapped_column(Text)


class TransactionLine(Base):
    __tablename__ = "transaction_line"
    __table_args__ = (
        Index("ix_transaction_line_load", "load_id"),
        Index("ix_transaction_line_customer", "customer_id"),
        Index("ix_transaction_line_invoice_date", "invoice_date"),
        {"schema": "landing"},
    )

    line_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    load_id: Mapped[int] = mapped_column(BigInteger)
    invoice: Mapped[str] = mapped_column(Text)
    stock_code: Mapped[str] = mapped_column(Text)
    description: Mapped[str] = mapped_column(Text)
    quantity: Mapped[int] = mapped_column(Integer)
    invoice_date: Mapped[datetime] = mapped_column(DateTime(timezone=False))
    price: Mapped[Decimal] = mapped_column(Numeric(18, 6))
    customer_id: Mapped[str | None] = mapped_column(Text)
    country: Mapped[str] = mapped_column(Text)


class SurveyResponse(Base):
    __tablename__ = "survey_response"
    __table_args__ = (
        Index("ix_survey_response_load", "load_id"),
        {"schema": "landing"},
    )

    response_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    load_id: Mapped[int] = mapped_column(BigInteger)
    customer_id: Mapped[str | None] = mapped_column(Text)
    invoice: Mapped[str | None] = mapped_column(Text)
    order_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=False))
    start_date: Mapped[datetime] = mapped_column(DateTime(timezone=False))
    end_date: Mapped[datetime] = mapped_column(DateTime(timezone=False))
    recorded_date: Mapped[datetime] = mapped_column(DateTime(timezone=False))
    nps: Mapped[int] = mapped_column(Integer)
    csat: Mapped[int] = mapped_column(Integer)
    delivery_rating: Mapped[int] = mapped_column(Integer)
    product_quality: Mapped[int] = mapped_column(Integer)
    value_for_money: Mapped[int] = mapped_column(Integer)
    support_quality: Mapped[int] = mapped_column(Integer)
    website_experience: Mapped[int] = mapped_column(Integer)
    touchpoint: Mapped[str] = mapped_column(Text)
    comment_text: Mapped[str] = mapped_column(Text)
    distribution_channel: Mapped[str] = mapped_column(Text)
    user_language: Mapped[str] = mapped_column(Text)
    duration_seconds: Mapped[int] = mapped_column(Integer)
    data_class: Mapped[str] = mapped_column(Text)


class SurveyManifest(Base):
    __tablename__ = "survey_manifest"
    __table_args__ = (
        Index("ix_survey_manifest_load", "load_id"),
        {"schema": "landing"},
    )

    response_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    load_id: Mapped[int] = mapped_column(BigInteger)
    customer_id: Mapped[str] = mapped_column(Text)
    invoice: Mapped[str] = mapped_column(Text)
    theme: Mapped[str] = mapped_column(Text)
    sentiment: Mapped[str] = mapped_column(Text)
    comment_present: Mapped[bool] = mapped_column(Boolean)
    feature_cutoff: Mapped[datetime] = mapped_column(DateTime(timezone=False))
    future_invoices_excluded: Mapped[str] = mapped_column(Text)
    seed: Mapped[int] = mapped_column(Integer)


class CommentClassification(Base):
    __tablename__ = "comment_classification"
    __table_args__ = (
        Index("ix_comment_classification_load", "load_id"),
        {"schema": "landing"},
    )

    response_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    load_id: Mapped[int] = mapped_column(BigInteger)
    theme_code: Mapped[str | None] = mapped_column(Text)
    confidence: Mapped[Decimal] = mapped_column(Numeric(6, 5))
    review_status: Mapped[str] = mapped_column(Text)
    review_reason: Mapped[str | None] = mapped_column(Text)
    prompt_a_theme: Mapped[str | None] = mapped_column(Text)
    prompt_b_theme: Mapped[str | None] = mapped_column(Text)
    prompt_a_confidence: Mapped[Decimal | None] = mapped_column(Numeric(6, 5))
    prompt_b_confidence: Mapped[Decimal | None] = mapped_column(Numeric(6, 5))
    model_name: Mapped[str] = mapped_column(Text)


class ChurnScore(Base):
    __tablename__ = "churn_score"
    __table_args__ = (
        Index("ix_churn_score_load", "load_id"),
        {"schema": "landing"},
    )

    customer_id: Mapped[str] = mapped_column(Text, primary_key=True)
    score_date: Mapped[datetime] = mapped_column(DateTime(timezone=False), primary_key=True)
    model_name: Mapped[str] = mapped_column(Text, primary_key=True)
    load_id: Mapped[int] = mapped_column(BigInteger)
    recency_days: Mapped[int] = mapped_column(Integer)
    frequency: Mapped[int] = mapped_column(Integer)
    monetary_value: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    cancellation_rate: Mapped[Decimal] = mapped_column(Numeric(10, 6))
    latest_nps: Mapped[int | None] = mapped_column(Integer)
    latest_csat: Mapped[int | None] = mapped_column(Integer)
    detractor_flag: Mapped[int] = mapped_column(Integer)
    negative_theme_count: Mapped[int] = mapped_column(Integer)
    churn_probability: Mapped[Decimal] = mapped_column(Numeric(10, 6))


def ensure_landing(engine) -> None:
    with engine.begin() as connection:
        connection.execute(text("create schema if not exists landing"))
        connection.execute(text("create schema if not exists ops"))
    Base.metadata.create_all(engine)
