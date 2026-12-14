from unittest.mock import MagicMock

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.api.routes import health
from app.db import session
from app.main import app


def test_health_endpoint_returns_expected_response() -> None:
    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "healthy",
        "service": "Agentic GenAI Maintenance Copilot",
        "version": "0.1.0",
    }


@pytest.mark.parametrize(
    ("checkpoint_ready", "schema_ready", "expected_status"),
    [(True, True, 200), (True, False, 503), (False, True, 503)],
)
def test_readiness_checks_required_dependencies(
    monkeypatch, checkpoint_ready, schema_ready, expected_status
) -> None:
    monkeypatch.setattr(health, "checkpoint_storage_is_ready", lambda _: checkpoint_ready)
    database_probe = MagicMock(return_value=schema_ready)
    monkeypatch.setattr(health, "postgres_schema_is_ready", database_probe)

    if expected_status == 200:
        assert health.readiness_check().status == "ready"
    else:
        with pytest.raises(HTTPException) as error:
            health.readiness_check()
        assert error.value.status_code == expected_status
    assert database_probe.call_count == int(checkpoint_ready)


def test_readiness_hides_database_failure(monkeypatch) -> None:
    monkeypatch.setattr(health, "checkpoint_storage_is_ready", lambda _: True)
    monkeypatch.setattr(
        health,
        "postgres_schema_is_ready",
        MagicMock(side_effect=OperationalError(None, None, RuntimeError("private DSN"))),
    )

    with pytest.raises(HTTPException) as error:
        health.readiness_check()

    assert health.health_check().status == "healthy"
    assert error.value.status_code == 503
    assert error.value.detail == "Required application dependencies are unavailable."


def test_checkpoint_probe_does_not_create_state(tmp_path) -> None:
    checkpoint = tmp_path / "checkpoints.sqlite"
    assert health.checkpoint_storage_is_ready(str(checkpoint))
    assert not checkpoint.exists()
    assert not health.checkpoint_storage_is_ready(str(tmp_path / "absent" / checkpoint.name))
    assert not health.checkpoint_storage_is_ready(str(tmp_path))
    assert not health.checkpoint_storage_is_ready(":memory:")


@pytest.mark.parametrize(
    ("schema_present", "revisions", "expected"),
    [
        (True, ["91c7e4d20b6a"], True),
        (True, ["2ad6f90ce481"], False),
        (True, ["b34d4e6cf271"], False),
        (True, ["8f40bd68f3e2"], False),
        (True, ["old"], False),
        (False, [], False),
    ],
)
def test_postgres_probe_requires_tables_and_current_migrations(
    monkeypatch, schema_present, revisions, expected
) -> None:
    app_engine = MagicMock()
    app_engine.url.get_backend_name.return_value = "postgresql"
    probe_engine = MagicMock()
    connection = probe_engine.connect.return_value.__enter__.return_value
    connection.scalar.return_value = schema_present
    connection.scalars.return_value = revisions
    monkeypatch.setattr(session, "engine", app_engine)
    create_probe_engine = MagicMock(return_value=probe_engine)
    monkeypatch.setattr(session, "create_engine", create_probe_engine)

    assert session.postgres_schema_is_ready() is expected

    assert create_probe_engine.call_args.kwargs["connect_args"]["connect_timeout"] == 2
    tables = connection.scalar.call_args.args[1]["tables"]
    assert {
        "assets",
        "approvals",
        "rag_chunks",
        "model_call_attempts",
        "alembic_version",
        "inference_budget_state",
        "inference_budget_days",
        "inference_budget_reservations",
    } <= set(tables)
    assert connection.scalars.call_count == int(schema_present)
    probe_engine.dispose.assert_called_once()
