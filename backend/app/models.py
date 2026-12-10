"""Database schema.

Notable choices:
  * `Conversation` has NO transcript column for payments scored in production.
    The bank stores the envelope -- score, tactics, timing. `local_excerpt` is
    nullable and is only ever populated by the demo attack simulator, which is
    explicitly labelled as a simulation in the UI. The schema is the privacy
    guarantee: there is nowhere to put the transcript.
  * `AuditEvent` is hash-chained. Each row stores the SHA-256 of
    (prev_hash + canonical payload), so deleting or editing any row breaks every
    hash after it. That makes the log tamper-EVIDENT; it does not make it
    tamper-proof, which would need an external anchor.
"""
from __future__ import annotations

import datetime as dt

from sqlalchemy import (
    Boolean, DateTime, Float, ForeignKey, Index, Integer, JSON, String, Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def _now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(255), default="")
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(32), default="analyst")  # analyst|admin|customer
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_now)


class Customer(Base):
    __tablename__ = "customers"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    display_name: Mapped[str] = mapped_column(String(120), default="")
    age_band: Mapped[str] = mapped_column(String(16), default="31-45")
    account_age_days: Mapped[int] = mapped_column(Integer, default=900)
    kyc_tier: Mapped[int] = mapped_column(Integer, default=2)
    balance: Mapped[float] = mapped_column(Float, default=100000.0)
    typical_hour: Mapped[int] = mapped_column(Integer, default=14)
    log_amt_mu: Mapped[float] = mapped_column(Float, default=7.5)
    log_amt_sigma: Mapped[float] = mapped_column(Float, default=1.0)
    frozen: Mapped[bool] = mapped_column(Boolean, default=False)
    preferred_lang: Mapped[str] = mapped_column(String(16), default="en")


class Payment(Base):
    __tablename__ = "payments"
    # Composite, not two single-column indexes. Every feature build asks for
    # one customer's payments inside a time window, and SQLite uses only ONE
    # index per table scan -- so it filtered on customer_id and then walked
    # the rest. scripts/14_load_test.py measured p50 rising from 55ms on a
    # fresh database to 176ms at 1,872 payments, which is the shape of a scan
    # rather than a lookup.
    __table_args__ = (
        Index("ix_payments_customer_created", "customer_id", "created_at"),
    )
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    customer_id: Mapped[str] = mapped_column(String(32), ForeignKey("customers.id"), index=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)
    amount: Mapped[float] = mapped_column(Float)
    payee_id: Mapped[str] = mapped_column(String(40), index=True)
    payee_label: Mapped[str] = mapped_column(String(120), default="")
    channel: Mapped[str] = mapped_column(String(24), default="upi")

    risk_score: Mapped[float] = mapped_column(Float, default=0.0)
    risk_band: Mapped[str] = mapped_column(String(16), default="low")
    action: Mapped[str] = mapped_column(String(24), default="approve")
    action_source: Mapped[str] = mapped_column(String(24), default="policy")  # policy|analyst
    status: Mapped[str] = mapped_column(String(24), default="completed")
    # completed | held | blocked | released | pending_verification

    features_json: Mapped[dict] = mapped_column(JSON, default=dict)
    explanation_json: Mapped[dict] = mapped_column(JSON, default=dict)
    expected_costs_json: Mapped[dict] = mapped_column(JSON, default=dict)
    conv_envelope_json: Mapped[dict] = mapped_column(JSON, default=dict)
    # Stored at authorisation time, deliberately. An analyst opening a case
    # weeks later must see the counterfactual that was true WHEN THE DECISION
    # WAS MADE, not one recomputed against a model that has since been
    # retrained -- otherwise the explanation quietly stops describing the
    # decision it is meant to justify.
    counterfactual_json: Mapped[dict] = mapped_column(JSON, default=dict)
    evidence_guard_json: Mapped[dict] = mapped_column(JSON, default=dict)
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=False)
    scenario: Mapped[str] = mapped_column(String(48), default="")

    customer = relationship("Customer")


class Conversation(Base):
    """The bank's record of a conversation. Deliberately missing the transcript."""
    __tablename__ = "conversations"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    customer_id: Mapped[str] = mapped_column(String(32), ForeignKey("customers.id"), index=True)
    ended_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)
    channel: Mapped[str] = mapped_column(String(24), default="call")
    score: Mapped[float] = mapped_column(Float, default=0.0)
    tactics_json: Mapped[list] = mapped_column(JSON, default=list)
    duration_seconds: Mapped[int] = mapped_column(Integer, default=0)
    detector_version: Mapped[str] = mapped_column(String(40), default="")
    # Only ever set by the demo attack simulator, never by the production path.
    local_excerpt: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=False)


class Case(Base):
    __tablename__ = "cases"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    payment_id: Mapped[str] = mapped_column(String(40), ForeignKey("payments.id"), index=True)
    customer_id: Mapped[str] = mapped_column(String(32), index=True)
    state: Mapped[str] = mapped_column(String(24), default="open")  # open|escalated|closed
    disposition: Mapped[str] = mapped_column(String(32), default="")  # confirmed_scam|false_positive|unclear
    assignee: Mapped[str] = mapped_column(String(255), default="")
    opened_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_now)
    closed_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    __table_args__ = (UniqueConstraint("payment_id", name="uq_case_payment"),)


class AnalystFeedback(Base):
    """Stored for retraining. The label an analyst assigns is the only real
    ground truth this system will ever see in deployment."""
    __tablename__ = "analyst_feedback"
    id: Mapped[int] = mapped_column(primary_key=True)
    payment_id: Mapped[str] = mapped_column(String(40), index=True)
    user_email: Mapped[str] = mapped_column(String(255))
    label: Mapped[str] = mapped_column(String(32))     # scam|legitimate|unclear
    was_action_right: Mapped[bool] = mapped_column(Boolean, default=True)
    comment: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_now)


class AuditEvent(Base):
    __tablename__ = "audit_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)
    actor: Mapped[str] = mapped_column(String(255), default="system")
    action: Mapped[str] = mapped_column(String(64))
    target_type: Mapped[str] = mapped_column(String(32), default="")
    target_id: Mapped[str] = mapped_column(String(64), default="")
    payload_json: Mapped[dict] = mapped_column(JSON, default=dict)
    prev_hash: Mapped[str] = mapped_column(String(64), default="")
    entry_hash: Mapped[str] = mapped_column(String(64), default="", index=True)
