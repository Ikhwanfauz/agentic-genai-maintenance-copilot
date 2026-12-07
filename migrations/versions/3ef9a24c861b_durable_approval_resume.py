"""Add durable approval jobs and bind new checkpoint-backed proposals."""

import sqlalchemy as sa
from alembic import op

revision = "3ef9a24c861b"
down_revision = "4b8f2c1d7e90"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("agent_runs") as table:
        table.add_column(sa.Column("checkpoint_backend", sa.String(16)))
        table.create_check_constraint(
            "ck_agent_runs_checkpoint_binding",
            "checkpoint_backend IS NULL OR (checkpoint_backend = 'postgres' AND thread_id = id)",
        )
    with op.batch_alter_table("work_orders") as table:
        table.add_column(sa.Column("source_run_id", sa.String(36)))
        table.create_foreign_key(
            "fk_work_orders_source_run",
            "agent_runs",
            ["source_run_id"],
            ["id"],
            ondelete="RESTRICT",
        )
        table.create_unique_constraint("uq_work_orders_source_run", ["source_run_id"])
    op.create_table(
        "approval_resume_jobs",
        sa.Column(
            "run_id",
            sa.String(36),
            sa.ForeignKey("agent_runs.id", ondelete="RESTRICT"),
            primary_key=True,
        ),
        sa.Column(
            "approval_id",
            sa.Integer(),
            sa.ForeignKey("approvals.id", ondelete="RESTRICT"),
            nullable=False,
            unique=True,
        ),
        sa.Column("checkpoint_id", sa.String(128), nullable=False),
        sa.Column("interrupt_id", sa.String(128), nullable=False),
        sa.Column("request_digest", sa.String(64), nullable=False),
        sa.Column("state", sa.String(16), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("available_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("error_code", sa.String(40)),
        sa.CheckConstraint("state IN ('pending', 'completed', 'blocked')", name="ck_resume_state"),
        sa.CheckConstraint("attempts >= 0", name="ck_resume_attempts"),
    )
    op.create_index("ix_resume_jobs_due", "approval_resume_jobs", ["state", "available_at"])


def downgrade() -> None:
    raise RuntimeError("Downgrade would discard approval recovery records. Use forward recovery.")
