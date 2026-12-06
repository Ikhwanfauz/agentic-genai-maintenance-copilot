from datetime import datetime
from enum import StrEnum
from uuid import uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class PrincipalRole(StrEnum):
    OPERATOR = "operator"
    SUPERVISOR = "supervisor"


class Principal(Base):
    __tablename__ = "auth_principals"
    __table_args__ = (
        UniqueConstraint("issuer", "subject", name="uq_auth_principals_identity"),
        CheckConstraint("role IN ('operator', 'supervisor')", name="ck_auth_principals_role"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    issuer: Mapped[str] = mapped_column(String(255), nullable=False)
    subject: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(16), nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class MfaAttempt(Base):
    __tablename__ = "auth_mfa_attempts"

    principal_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("auth_principals.id", ondelete="CASCADE"), primary_key=True
    )
    window_started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False)
