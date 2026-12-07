"""Persist single-use approval TOTP claims.

Revision ID: 8f40bd68f3e2
Revises: 3ef9a24c861b
"""

import sqlalchemy as sa
from alembic import op

revision = "8f40bd68f3e2"
down_revision = "3ef9a24c861b"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "approval_totp_replay_claims",
        sa.Column("principal_id", sa.String(36), nullable=False),
        sa.Column("fingerprint", sa.LargeBinary(32), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("length(fingerprint) = 32", name="ck_approval_totp_fingerprint_length"),
        sa.ForeignKeyConstraint(["principal_id"], ["auth_principals.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("principal_id", "fingerprint"),
    )
    op.create_index(
        "ix_approval_totp_replay_claims_expires_at", "approval_totp_replay_claims", ["expires_at"]
    )


def downgrade() -> None:
    connection = op.get_bind()
    if connection.dialect.name == "postgresql":
        connection.exec_driver_sql(
            "LOCK TABLE approval_totp_replay_claims IN ACCESS EXCLUSIVE MODE"
        )
    if connection.exec_driver_sql("SELECT 1 FROM approval_totp_replay_claims LIMIT 1").first():
        raise RuntimeError(
            "Pause approvals, drain tokens and prune expired claims before downgrade."
        )
    op.drop_table("approval_totp_replay_claims")
