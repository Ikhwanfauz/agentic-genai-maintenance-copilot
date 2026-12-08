"""Add model-call accounting alongside existing run telemetry."""

import sqlalchemy as sa
from alembic import op

revision = "b34d4e6cf271"
down_revision = "8f40bd68f3e2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("agent_runs", sa.Column("usage_accounting_version", sa.Integer()))
    op.create_table(
        "model_call_attempts",
        sa.Column("run_id", sa.String(36), nullable=False),
        sa.Column("task_id", sa.String(36), nullable=False),
        sa.Column("purpose", sa.String(16), nullable=False),
        sa.Column("provider", sa.String(16), nullable=False),
        sa.Column("configured_model", sa.String(200)),
        sa.Column("deployment", sa.String(200)),
        sa.Column("billing_region", sa.String(100)),
        sa.Column("billing_sku", sa.String(100)),
        sa.Column("outcome", sa.String(16), nullable=False),
        sa.Column("usage_status", sa.String(16), nullable=False),
        sa.Column("cost_status", sa.String(16), nullable=False),
        sa.Column("provider_attempts", sa.Integer()),
        sa.Column("input_tokens", sa.Integer()),
        sa.Column("output_tokens", sa.Integer()),
        sa.Column("total_tokens", sa.Integer()),
        sa.Column("observations", sa.JSON()),
        sa.Column("estimated_cost_usd", sa.Numeric(24, 12)),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("settled_at", sa.DateTime(timezone=True)),
        sa.PrimaryKeyConstraint("run_id", "task_id"),
        sa.ForeignKeyConstraint(["run_id"], ["agent_runs.id"], ondelete="RESTRICT"),
        sa.CheckConstraint(
            "purpose IN ('investigation', 'synthesis')", name="ck_model_call_purpose"
        ),
        sa.CheckConstraint(
            "outcome IN ('started', 'returned', 'uncertain', 'not_sent')",
            name="ck_model_call_outcome",
        ),
        sa.CheckConstraint(
            "usage_status IN ('unknown', 'partial', 'complete', 'not_sent')",
            name="ck_model_call_usage_status",
        ),
        sa.CheckConstraint(
            "cost_status IN ('unknown', 'unpriced', 'estimated', 'not_sent')",
            name="ck_model_call_cost_status",
        ),
    )


def downgrade() -> None:
    connection = op.get_bind()
    if connection.dialect.name == "postgresql":
        connection.exec_driver_sql("LOCK TABLE model_call_attempts IN ACCESS EXCLUSIVE MODE")
    if connection.exec_driver_sql("SELECT 1 FROM model_call_attempts LIMIT 1").first():
        raise RuntimeError("Preserve model usage accounting before downgrading.")
    op.drop_table("model_call_attempts")
    op.drop_column("agent_runs", "usage_accounting_version")
