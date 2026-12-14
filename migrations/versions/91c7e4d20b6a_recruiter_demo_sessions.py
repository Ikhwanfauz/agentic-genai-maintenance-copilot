"""Add recruiter session isolation without changing existing account permissions."""

import sqlalchemy as sa
from alembic import op

revision = "91c7e4d20b6a"
down_revision = "2ad6f90ce481"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("auth_principals") as batch:
        batch.add_column(
            sa.Column("recruiter_demo", sa.Boolean(), nullable=False, server_default=sa.false())
        )
        batch.create_check_constraint(
            "ck_auth_recruiter_role", "NOT recruiter_demo OR role = 'operator'"
        )
    op.create_table(
        "recruiter_demo_sessions",
        sa.Column("session_id", sa.String(length=128), primary_key=True),
        sa.Column("principal_id", sa.String(length=36), nullable=False),
        sa.Column("mode", sa.String(length=24), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["principal_id"], ["auth_principals.id"], ondelete="RESTRICT"),
        sa.CheckConstraint("mode IN ('operator', 'supervisor_preview')", name="ck_demo_mode"),
        sa.CheckConstraint("revision > 0", name="ck_demo_revision"),
    )
    with op.batch_alter_table("agent_runs") as batch:
        batch.add_column(sa.Column("demo_session_id", sa.String(length=128), nullable=True))
        batch.create_foreign_key(
            "fk_agent_runs_demo_session",
            "recruiter_demo_sessions",
            ["demo_session_id"],
            ["session_id"],
            ondelete="RESTRICT",
        )
        batch.create_index("ix_agent_runs_demo_session_id", ["demo_session_id"])


def downgrade() -> None:
    # Removing scope bindings while demo data exists would change its visibility.
    connection = op.get_bind()
    if connection.execute(sa.text("SELECT 1 FROM recruiter_demo_sessions LIMIT 1")).first() or (
        connection.execute(
            sa.text("SELECT 1 FROM auth_principals WHERE recruiter_demo LIMIT 1")
        ).first()
    ):
        raise RuntimeError("Retire the approved demo data and accounts before downgrading.")
    with op.batch_alter_table("agent_runs") as batch:
        batch.drop_index("ix_agent_runs_demo_session_id")
        batch.drop_constraint("fk_agent_runs_demo_session", type_="foreignkey")
        batch.drop_column("demo_session_id")
    op.drop_table("recruiter_demo_sessions")
    with op.batch_alter_table("auth_principals") as batch:
        batch.drop_constraint("ck_auth_recruiter_role", type_="check")
        batch.drop_column("recruiter_demo")
