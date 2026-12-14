from datetime import datetime
from enum import StrEnum
from uuid import uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    UniqueConstraint,
    false,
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
        CheckConstraint("NOT recruiter_demo OR role = 'operator'", name="ck_auth_recruiter_role"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    issuer: Mapped[str] = mapped_column(String(255), nullable=False)
    subject: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(16), nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    recruiter_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=false())


class RecruiterDemoSession(Base):
    __tablename__ = "recruiter_demo_sessions"
    __table_args__ = (
        CheckConstraint("mode IN ('operator', 'supervisor_preview')", name="ck_demo_mode"),
        CheckConstraint("revision > 0", name="ck_demo_revision"),
    )

    session_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    principal_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("auth_principals.id", ondelete="RESTRICT"), nullable=False
    )
    mode: Mapped[str] = mapped_column(String(24), nullable=False)
    revision: Mapped[int] = mapped_column(Integer, nullable=False)


class MfaAttempt(Base):
    __tablename__ = "auth_mfa_attempts"

    principal_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("auth_principals.id", ondelete="CASCADE"), primary_key=True
    )
    window_started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False)


class ApprovalTotpReplayClaim(Base):
    __tablename__ = "approval_totp_replay_claims"
    __table_args__ = (
        CheckConstraint("length(fingerprint) = 32", name="ck_approval_totp_fingerprint_length"),
        Index("ix_approval_totp_replay_claims_expires_at", "expires_at"),
    )

    principal_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("auth_principals.id", ondelete="CASCADE"), primary_key=True
    )
    fingerprint: Mapped[bytes] = mapped_column(LargeBinary(32), primary_key=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
