from collections.abc import Generator
from functools import lru_cache
from pathlib import Path
from typing import Any

from alembic.script import ScriptDirectory
from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.db.base import Base


def _ensure_sqlite_directory(database_url: str) -> None:
    url = make_url(database_url)

    if url.get_backend_name() != "sqlite":
        return

    database_path = url.database

    if not database_path or database_path == ":memory:":
        return

    Path(database_path).parent.mkdir(parents=True, exist_ok=True)


def create_database_engine(database_url: str) -> Engine:
    url = make_url(database_url)
    is_sqlite = url.get_backend_name() == "sqlite"

    _ensure_sqlite_directory(database_url)

    database_engine = create_engine(
        database_url,
        pool_pre_ping=True,
        connect_args={"check_same_thread": False} if is_sqlite else {},
    )

    if is_sqlite:

        @event.listens_for(database_engine, "connect")
        def enable_sqlite_foreign_keys(
            dbapi_connection: Any,
            _connection_record: Any,
        ) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    return database_engine


settings = get_settings()
engine = create_database_engine(settings.database_url)

SessionLocal = sessionmaker(
    bind=engine,
    class_=Session,
    autoflush=False,
    expire_on_commit=False,
)


@lru_cache(maxsize=1)
def _expected_migration_heads() -> frozenset[str]:
    migrations = Path(__file__).resolve().parents[2] / "migrations"
    return frozenset(ScriptDirectory(str(migrations)).get_heads())


def postgres_schema_is_ready(*, require_no_legacy_runs: bool = False) -> bool:
    if engine.url.get_backend_name() != "postgresql":
        return False

    probe_engine = create_engine(
        engine.url,
        poolclass=NullPool,
        connect_args={
            "connect_timeout": 2,
            "options": "-c statement_timeout=2000 -c default_transaction_read_only=on",
        },
    )
    try:
        with probe_engine.connect() as connection:
            tables = [*Base.metadata.tables, "alembic_version"]
            schema_present = connection.scalar(
                text(
                    "SELECT EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'vector') "
                    "AND NOT EXISTS (SELECT 1 "
                    "FROM unnest(CAST(:tables AS text[])) AS required(name) "
                    "WHERE to_regclass(required.name) IS NULL)"
                ),
                {"tables": tables},
            )
            if not schema_present:
                return False
            revisions = connection.scalars(text("SELECT version_num FROM alembic_version"))
            if frozenset(revisions) != _expected_migration_heads():
                return False
            if require_no_legacy_runs:
                return not connection.scalar(
                    text(
                        "SELECT EXISTS (SELECT 1 FROM public.agent_runs "
                        "WHERE checkpoint_backend IS NULL AND owner_id IS NOT NULL "
                        "AND status IN ('running', 'waiting_for_approval'))"
                    )
                )
            return True
    finally:
        probe_engine.dispose()


def get_db() -> Generator[Session, None, None]:
    database_session = SessionLocal()

    try:
        yield database_session
    finally:
        database_session.close()
