"""Add the inference budget reservation foundation without provisioning a budget."""

import sqlalchemy as sa
from alembic import op

revision = "2ad6f90ce481"
down_revision = "b34d4e6cf271"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "inference_budget_state",
        sa.Column("id", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("scope", sa.String(length=100), nullable=False),
        sa.Column("policy_version", sa.String(length=100), nullable=False),
        sa.Column("per_run_usd", sa.Numeric(precision=24, scale=12), nullable=False),
        sa.Column("daily_usd", sa.Numeric(precision=24, scale=12), nullable=False),
        sa.Column("lease_seconds", sa.Integer(), nullable=False),
        sa.Column("opening_evidence_ref", sa.String(length=100), nullable=False),
        sa.Column("opening_utc_day", sa.Date(), nullable=False),
        sa.Column("outstanding_usd", sa.Numeric(precision=24, scale=12), nullable=False),
        sa.Column("paused_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("id = 1", name="ck_inference_budget_singleton"),
        sa.CheckConstraint("lease_seconds BETWEEN 1 AND 3600", name="ck_inference_budget_lease"),
        sa.CheckConstraint("length(opening_evidence_ref) > 0", name="ck_inference_budget_opening"),
        sa.CheckConstraint(
            "per_run_usd > 0 AND daily_usd > 0 AND outstanding_usd >= 0",
            name="ck_inference_budget_amounts",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "inference_budget_days",
        sa.Column("budget_id", sa.Integer(), nullable=False),
        sa.Column("utc_day", sa.Date(), nullable=False),
        sa.Column("settled_usd", sa.Numeric(precision=24, scale=12), nullable=False),
        sa.CheckConstraint("settled_usd >= 0", name="ck_inference_budget_day_amount"),
        sa.ForeignKeyConstraint(["budget_id"], ["inference_budget_state.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("budget_id", "utc_day"),
    )
    op.create_table(
        "inference_budget_reservations",
        sa.Column("run_id", sa.String(length=36), nullable=False),
        sa.Column("task_id", sa.String(length=36), nullable=False),
        sa.Column("budget_id", sa.Integer(), nullable=False),
        sa.Column("utc_day", sa.Date(), nullable=False),
        sa.Column("policy_version", sa.String(length=100), nullable=False),
        sa.Column("profile_version", sa.String(length=100), nullable=False),
        sa.Column("state", sa.String(length=24), nullable=False),
        sa.Column("reserved_usd", sa.Numeric(precision=24, scale=12), nullable=False),
        sa.Column("charge_usd", sa.Numeric(precision=24, scale=12), nullable=True),
        sa.Column("input_token_bound", sa.Integer(), nullable=False),
        sa.Column("output_token_cap", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("dispatch_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("unresolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("result_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolution_id", sa.String(length=36), nullable=True),
        sa.Column("maintainer_id", sa.String(length=100), nullable=True),
        sa.Column("evidence_ref", sa.String(length=100), nullable=True),
        sa.Column("reason_code", sa.String(length=100), nullable=True),
        sa.CheckConstraint(
            "(resolution_id IS NULL AND maintainer_id IS NULL AND evidence_ref IS NULL "
            "AND reason_code IS NULL) OR (state = 'settled' AND resolution_id IS NOT NULL "
            "AND maintainer_id IS NOT NULL AND evidence_ref IS NOT NULL "
            "AND reason_code IS NOT NULL)",
            name="ck_inference_budget_resolution_evidence",
        ),
        sa.CheckConstraint(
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
        sa.CheckConstraint(
            "reserved_usd > 0 AND (charge_usd IS NULL OR charge_usd >= 0) "
            "AND input_token_bound >= 0 AND output_token_cap > 0 AND expires_at > created_at",
            name="ck_inference_budget_reservation_values",
        ),
        sa.ForeignKeyConstraint(
            ["budget_id", "utc_day"],
            ["inference_budget_days.budget_id", "inference_budget_days.utc_day"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["run_id", "task_id"],
            ["model_call_attempts.run_id", "model_call_attempts.task_id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("run_id", "task_id"),
        sa.UniqueConstraint("resolution_id", name="uq_inference_budget_resolution"),
    )
    op.create_index(
        "ix_inference_budget_reservations_run_state",
        "inference_budget_reservations",
        ["run_id", "state"],
        unique=False,
    )


def downgrade() -> None:
    connection = op.get_bind()
    tables = ("inference_budget_state", "inference_budget_days", "inference_budget_reservations")
    if connection.dialect.name == "postgresql":
        connection.exec_driver_sql(
            "LOCK TABLE inference_budget_state, inference_budget_days, "
            "inference_budget_reservations IN ACCESS EXCLUSIVE MODE"
        )
    for table in tables:
        if connection.exec_driver_sql(f"SELECT 1 FROM {table} LIMIT 1").first():
            raise RuntimeError(
                "Preserve the inference budget and its liabilities before downgrading."
            )
    for table in reversed(tables):
        op.drop_table(table)
