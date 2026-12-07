"""Explicit checkpoint bootstrap and read-only legacy inventory."""

import argparse
import sqlite3
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.agent.postgres_checkpoint import (
    checkpoint_saver,
    connect_checkpoint,
    postgres_checkpoint_is_ready,
)
from app.core.config import get_settings
from app.models.agent_log import AgentRun
from app.models.enums import AgentRunStatus


def active_legacy_runs(database: Session) -> int:
    return (
        database.scalar(
            select(func.count())
            .select_from(AgentRun)
            .where(
                AgentRun.checkpoint_backend.is_(None),
                AgentRun.owner_id.is_not(None),
                AgentRun.status.in_((AgentRunStatus.RUNNING, AgentRunStatus.WAITING_FOR_APPROVAL)),
            )
        )
        or 0
    )


def setup_test_checkpoints(database_url: str) -> None:
    url = make_url(database_url)
    if (
        url.drivername != "postgresql+psycopg"
        or (url.host, url.port, url.database, url.username)
        != ("127.0.0.1", 15432, "maintenance_copilot_v2_test", "maintenance_v2_test")
        or url.query
        or not url.password
    ):
        raise ValueError("Expected the isolated V2 test database.")
    with connect_checkpoint(database_url) as connection:
        with connection.transaction():
            connection.execute("SET TRANSACTION READ ONLY")
            identity = connection.execute(
                "SELECT current_database() AS db, current_user AS role"
            ).fetchone()
            if identity != {"db": url.database, "role": url.username}:
                raise ValueError("Unexpected PostgreSQL identity.")
        connection.execute("CREATE SCHEMA IF NOT EXISTS langgraph_checkpoints")
        checkpoint_saver(connection).setup()
    if not postgres_checkpoint_is_ready(database_url):
        raise RuntimeError("Checkpoint schema verification failed.")


def sqlite_inventory(path: Path) -> tuple[int, int]:
    source = path.resolve(strict=True)
    if not source.is_relative_to(Path.cwd().resolve()) or not source.is_file():
        raise ValueError("Expected a frozen SQLite copy inside the current V2 workspace.")
    if any(Path(f"{source}{suffix}").exists() for suffix in ("-wal", "-journal")):
        raise ValueError("SQLite inventory requires a frozen copy without a WAL or journal.")
    # Immutable mode prevents SQLite from creating journal or shared-memory files.
    connection = sqlite3.connect(source.as_uri() + "?mode=ro&immutable=1", uri=True)
    try:
        checkpoints = connection.execute(
            "SELECT count(*), count(DISTINCT thread_id) FROM checkpoints"
        ).fetchone()
        return checkpoints[0], checkpoints[1]
    finally:
        connection.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("setup-test")
    inventory = actions.add_parser("sqlite-inventory")
    inventory.add_argument("path", type=Path)
    args = parser.parse_args()
    try:
        if args.action == "setup-test":
            setup_test_checkpoints(get_settings().database_url)
            print("Isolated PostgreSQL checkpoint schema verified.")
        else:
            checkpoints, threads = sqlite_inventory(args.path)
            print(f"SQLite inventory: {checkpoints} checkpoints across {threads} threads.")
    except Exception as error:
        parser.exit(1, f"Checkpoint administration failed ({type(error).__name__}).\n")


if __name__ == "__main__":
    main()
