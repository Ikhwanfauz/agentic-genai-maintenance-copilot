from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class ReservationState(StrEnum):
    RESERVED = "reserved"
    DISPATCH_AUTHORIZED = "dispatch_authorized"
    UNRESOLVED = "unresolved"
    RESULT_RECEIVED = "result_received"
    SETTLED = "settled"
    CANCELLED = "cancelled"


class InferenceBudgetState(Base):
    __tablename__ = "inference_budget_state"
    __table_args__ = (
        CheckConstraint("id = 1", name="ck_inference_budget_singleton"),
        CheckConstraint(
            "per_run_usd > 0 AND daily_usd > 0 AND outstanding_usd >= 0",
            name="ck_inference_budget_amounts",
        ),
        CheckConstraint("lease_seconds BETWEEN 1 AND 3600", name="ck_inference_budget_lease"),
        CheckConstraint("length(opening_evidence_ref) > 0", name="ck_inference_budget_opening"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    scope: Mapped[str] = mapped_column(String(100))
    policy_version: Mapped[str] = mapped_column(String(100))
    per_run_usd: Mapped[Decimal] = mapped_column(Numeric(24, 12))
    daily_usd: Mapped[Decimal] = mapped_column(Numeric(24, 12))
    lease_seconds: Mapped[int] = mapped_column(Integer)
    opening_evidence_ref: Mapped[str] = mapped_column(String(100))
    opening_utc_day: Mapped[date] = mapped_column(Date)
    outstanding_usd: Mapped[Decimal] = mapped_column(Numeric(24, 12))
    paused_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class InferenceBudgetDay(Base):
    __tablename__ = "inference_budget_days"
    __table_args__ = (CheckConstraint("settled_usd >= 0", name="ck_inference_budget_day_amount"),)

    budget_id: Mapped[int] = mapped_column(
        ForeignKey("inference_budget_state.id", ondelete="RESTRICT"), primary_key=True
    )
    utc_day: Mapped[date] = mapped_column(Date, primary_key=True)
    settled_usd: Mapped[Decimal] = mapped_column(Numeric(24, 12))


class InferenceBudgetReservation(Base):
    __tablename__ = "inference_budget_reservations"
    __table_args__ = (
        ForeignKeyConstraint(
            ["run_id", "task_id"],
            ["model_call_attempts.run_id", "model_call_attempts.task_id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["budget_id", "utc_day"],
            ["inference_budget_days.budget_id", "inference_budget_days.utc_day"],
            ondelete="RESTRICT",
        ),
        UniqueConstraint("resolution_id", name="uq_inference_budget_resolution"),
        Index("ix_inference_budget_reservations_run_state", "run_id", "state"),
        CheckConstraint(
            "reserved_usd > 0 AND (charge_usd IS NULL OR charge_usd >= 0) "
            "AND input_token_bound >= 0 AND output_token_cap > 0 AND expires_at > created_at",
            name="ck_inference_budget_reservation_values",
        ),
        CheckConstraint(
            "(state IN ('reserved', 'cancelled')) = (dispatch_at IS NULL) "
            "AND (state IN ('result_received', 'settled')) = (charge_usd IS NOT NULL) "
            "AND (state IN ('settled', 'cancelled')) = (closed_at IS NOT NULL) "
            "AND (state <> 'unresolved' OR unresolved_at IS NOT NULL) "
            "AND (unresolved_at IS NULL OR state IN ('unresolved', 'result_received', 'settled')) "
            "AND (state IN ('reserved', 'dispatch_authorized', 'unresolved', 'cancelled') "
            "OR state = 'result_received' AND result_at IS NOT NULL "
            "OR state = 'settled' AND (result_at IS NOT NULL OR resolution_id IS NOT NULL))",
            name="ck_inference_budget_reservation_lifecycle",
        ),
        CheckConstraint(
            "(resolution_id IS NULL AND maintainer_id IS NULL AND evidence_ref IS NULL "
            "AND reason_code IS NULL) OR (state = 'settled' AND resolution_id IS NOT NULL "
            "AND maintainer_id IS NOT NULL AND evidence_ref IS NOT NULL "
            "AND reason_code IS NOT NULL)",
            name="ck_inference_budget_resolution_evidence",
        ),
    )

    run_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    task_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    budget_id: Mapped[int] = mapped_column(Integer)
    utc_day: Mapped[date] = mapped_column(Date)
    policy_version: Mapped[str] = mapped_column(String(100))
    profile_version: Mapped[str] = mapped_column(String(100))
    state: Mapped[str] = mapped_column(String(24))
    reserved_usd: Mapped[Decimal] = mapped_column(Numeric(24, 12))
    charge_usd: Mapped[Decimal | None] = mapped_column(Numeric(24, 12))
    input_token_bound: Mapped[int] = mapped_column(Integer)
    output_token_cap: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    dispatch_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    unresolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    result_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolution_id: Mapped[str | None] = mapped_column(String(36))
    maintainer_id: Mapped[str | None] = mapped_column(String(100))
    evidence_ref: Mapped[str | None] = mapped_column(String(100))
    reason_code: Mapped[str | None] = mapped_column(String(100))
