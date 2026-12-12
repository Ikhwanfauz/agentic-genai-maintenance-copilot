from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import JSON, CheckConstraint, DateTime, ForeignKey, Integer, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class ModelCallAttempt(Base):
    __tablename__ = "model_call_attempts"
    __table_args__ = (
        CheckConstraint("purpose IN ('investigation', 'synthesis')", name="ck_model_call_purpose"),
        CheckConstraint(
            "outcome IN ('started', 'returned', 'uncertain', 'not_sent')",
            name="ck_model_call_outcome",
        ),
        CheckConstraint(
            "usage_status IN ('unknown', 'partial', 'complete', 'not_sent')",
            name="ck_model_call_usage_status",
        ),
        CheckConstraint(
            "cost_status IN ('unknown', 'unpriced', 'estimated', 'not_sent')",
            name="ck_model_call_cost_status",
        ),
    )

    run_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("agent_runs.id", ondelete="RESTRICT"), primary_key=True
    )
    task_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    purpose: Mapped[str] = mapped_column(String(16))
    provider: Mapped[str] = mapped_column(String(16))
    configured_model: Mapped[str | None] = mapped_column(String(200))
    deployment: Mapped[str | None] = mapped_column(String(200))
    billing_region: Mapped[str | None] = mapped_column(String(100))
    billing_sku: Mapped[str | None] = mapped_column(String(100))
    outcome: Mapped[str] = mapped_column(String(16))
    usage_status: Mapped[str] = mapped_column(String(16))
    cost_status: Mapped[str] = mapped_column(String(16))
    provider_attempts: Mapped[int | None] = mapped_column(Integer)
    input_tokens: Mapped[int | None] = mapped_column(Integer)
    output_tokens: Mapped[int | None] = mapped_column(Integer)
    total_tokens: Mapped[int | None] = mapped_column(Integer)
    observations: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON)
    estimated_cost_usd: Mapped[Decimal | None] = mapped_column(Numeric(24, 12))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    settled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
