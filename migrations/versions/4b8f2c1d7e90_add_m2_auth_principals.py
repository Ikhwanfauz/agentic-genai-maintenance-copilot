"""Add caller ownership and approval attribution without changing historical rows."""

import sqlalchemy as sa
from alembic import op

revision = "4b8f2c1d7e90"
down_revision = "6f4506da2226"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "auth_principals",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("issuer", sa.String(255), nullable=False),
        sa.Column("subject", sa.String(255), nullable=False),
        sa.Column("role", sa.String(16), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.UniqueConstraint("issuer", "subject", name="uq_auth_principals_identity"),
        sa.CheckConstraint("role IN ('operator', 'supervisor')", name="ck_auth_principals_role"),
    )
    op.create_table(
        "auth_mfa_attempts",
        sa.Column(
            "principal_id",
            sa.String(36),
            sa.ForeignKey("auth_principals.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("window_started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
    )
    with op.batch_alter_table("agent_runs") as table:
        table.add_column(sa.Column("owner_id", sa.String(36)))
        table.create_foreign_key(
            "fk_agent_runs_owner", "auth_principals", ["owner_id"], ["id"], ondelete="RESTRICT"
        )
        table.create_index("ix_agent_runs_owner_id", ["owner_id"])
    with op.batch_alter_table("approvals") as table:
        table.add_column(sa.Column("decided_by_principal_id", sa.String(36)))
        table.create_foreign_key(
            "fk_approvals_decided_by_principal",
            "auth_principals",
            ["decided_by_principal_id"],
            ["id"],
            ondelete="RESTRICT",
        )


def downgrade() -> None:
    with op.batch_alter_table("approvals") as table:
        table.drop_constraint("fk_approvals_decided_by_principal", type_="foreignkey")
        table.drop_column("decided_by_principal_id")
    with op.batch_alter_table("agent_runs") as table:
        table.drop_index("ix_agent_runs_owner_id")
        table.drop_constraint("fk_agent_runs_owner", type_="foreignkey")
        table.drop_column("owner_id")
    op.drop_table("auth_mfa_attempts")
    op.drop_table("auth_principals")
