from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class ApprovalResumeJob(Base):
    __tablename__ = "approval_resume_jobs"
    __table_args__ = (
        CheckConstraint("state IN ('pending', 'completed', 'blocked')", name="ck_resume_state"),
        CheckConstraint("attempts >= 0", name="ck_resume_attempts"),
        Index("ix_resume_jobs_due", "state", "available_at"),
    )

    run_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("agent_runs.id", ondelete="RESTRICT"), primary_key=True
    )
    approval_id: Mapped[int] = mapped_column(
        ForeignKey("approvals.id", ondelete="RESTRICT"), unique=True
    )
    checkpoint_id: Mapped[str] = mapped_column(String(128))
    interrupt_id: Mapped[str] = mapped_column(String(128))
    request_digest: Mapped[str] = mapped_column(String(64))
    state: Mapped[str] = mapped_column(String(16), default="pending")
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    available_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    error_code: Mapped[str | None] = mapped_column(String(40))
