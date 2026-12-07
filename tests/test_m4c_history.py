import base64
import json
import os
from datetime import UTC, datetime, timedelta
from unittest.mock import Mock
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.api.auth import AccessToken, verify_api_token
from app.api.run_history import _encode_cursor, decode_history_cursor
from app.db.base import Base
from app.db.session import get_db
from app.main import create_app
from app.models.agent_log import AgentRun
from app.models.enums import AgentRunStatus
from app.models.principal import Principal

ISSUER = "https://m4c.test.invalid"
HISTORY = "/agent/runs"
POSTGRES = pytest.param(
    "postgres",
    marks=pytest.mark.skipif(
        os.getenv("RUN_POSTGRES_TESTS") != "1", reason="Requires verified V2-test PostgreSQL."
    ),
)


@pytest.fixture
def workspace(request):
    postgres = getattr(request, "param", "sqlite") == "postgres"
    if postgres:
        url = make_url(os.environ["V2_POSTGRES_TEST_URL"])
        assert not url.query and url.get_backend_name() == "postgresql"
        assert (url.host, url.port, url.database, url.username) == (
            "127.0.0.1",
            15432,
            "maintenance_copilot_v2_test",
            "maintenance_v2_test",
        )
        engine = create_engine(url, connect_args={"connect_timeout": 3})
    else:
        engine = create_engine(
            "sqlite+pysqlite:///:memory:",
            poolclass=StaticPool,
            connect_args={"check_same_thread": False},
        )
        Base.metadata.create_all(engine)
    try:
        with engine.connect() as connection:
            if postgres:
                with connection.begin():
                    connection.execute(text("SET TRANSACTION READ ONLY"))
                    assert connection.execute(
                        text("SELECT current_database(), current_user")
                    ).one() == ("maintenance_copilot_v2_test", "maintenance_v2_test")
            with connection.begin() as fixtures:
                with Session(connection) as session:
                    principals = {
                        name: Principal(
                            id=str(uuid4()),
                            issuer=ISSUER,
                            subject=str(uuid4()),
                            role=role,
                            active=name != "inactive",
                        )
                        for name, role in (
                            ("operator", "operator"),
                            ("peer", "operator"),
                            ("empty", "operator"),
                            ("supervisor", "supervisor"),
                            ("inactive", "operator"),
                        )
                    }
                    session.add_all(principals.values())
                    session.commit()

                    def add_run(owner, started_at, *, backend="postgres", run_id=None):
                        run_id = run_id or str(uuid4())
                        session.add(
                            AgentRun(
                                id=run_id,
                                thread_id=run_id,
                                checkpoint_backend=backend,
                                owner_id=principals[owner].id if owner else None,
                                user_query="Private synthetic test question",
                                started_at=started_at,
                                completed_at=started_at + timedelta(seconds=1),
                                status=AgentRunStatus.COMPLETED,
                            )
                        )
                        session.commit()
                        return run_id

                    current = principals["operator"].subject

                    def get_as(path, principal="operator", **options):
                        nonlocal current
                        current = principals[principal].subject
                        return client.get(path, **options)

                    runtime = Mock(side_effect=AssertionError("Read must not initialize LangGraph"))
                    app = create_app(runtime_factory=runtime)
                    app.dependency_overrides[verify_api_token] = lambda: AccessToken(
                        ISSUER, current, 0, "api", None
                    )

                    def database():
                        with Session(connection) as request_session:
                            yield request_session

                    app.dependency_overrides[get_db] = database
                    client = TestClient(app)
                    yield get_as, add_run, connection
                    runtime.assert_not_called()
                    fixtures.rollback()
    finally:
        engine.dispose()


@pytest.mark.parametrize("workspace", ["sqlite", POSTGRES], indirect=True)
def test_history_eligibility_and_scope(workspace):
    get_as, add_run, _ = workspace
    now = datetime.now(UTC)
    owned = add_run("operator", now)
    peer = add_run("peer", now)
    excluded = {
        add_run("operator", now - timedelta(days=31)),
        add_run(None, now),
        add_run("operator", now, backend=None),
    }
    response = get_as(HISTORY)
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.json() == {
        "items": [
            {
                "run_id": owned,
                "status": "completed",
                "started_at": now.isoformat().replace("+00:00", "Z"),
                "completed_at": (now + timedelta(seconds=1)).isoformat().replace("+00:00", "Z"),
            }
        ],
        "next_cursor": None,
    }
    supervisor = get_as(HISTORY, "supervisor", params={"limit": 50})
    assert supervisor.status_code == 200
    visible = {item["run_id"] for item in supervisor.json()["items"]}
    assert {owned, peer} <= visible
    assert not visible.intersection(excluded)
    assert get_as(HISTORY, "inactive").status_code == 403
    assert get_as(HISTORY, "empty").json() == {"items": [], "next_cursor": None}
    nonexistent_cursor = _encode_cursor(now + timedelta(seconds=1), str(uuid4()))
    assert get_as(HISTORY, params={"cursor": nonexistent_cursor}).json() == response.json()
    excluded_cursor = _encode_cursor(now, peer)
    assert get_as(HISTORY, "empty", params={"cursor": excluded_cursor}).json() == {
        "items": [],
        "next_cursor": None,
    }


@pytest.mark.parametrize("workspace", ["sqlite", POSTGRES], indirect=True)
def test_keyset_ties_and_newer_insertion(workspace):
    get_as, add_run, _ = workspace
    tied = datetime.now(UTC).replace(microsecond=123456)
    high, middle, low = sorted([add_run("operator", tied) for _ in range(3)], reverse=True)
    older = add_run("operator", tied - timedelta(microseconds=1))
    first = get_as(HISTORY, params={"limit": 2}).json()
    assert [item["run_id"] for item in first["items"]] == [high, middle]
    assert decode_history_cursor(first["next_cursor"]) == (tied, middle)
    newer = add_run("operator", tied + timedelta(seconds=1))
    second = get_as(HISTORY, params={"limit": 2, "cursor": first["next_cursor"]}).json()
    assert [item["run_id"] for item in second["items"]] == [low, older]
    assert second["next_cursor"] is None
    assert get_as(HISTORY).json()["items"][0]["run_id"] == newer


def test_page_bounds_and_future_status(workspace):
    get_as, add_run, connection = workspace
    now = datetime.now(UTC)
    for index in range(51):
        add_run("operator", now, run_id=str(UUID(int=index + 1)))
    assert len(get_as(HISTORY).json()["items"]) == 20
    page = get_as(HISTORY, params={"limit": 50}).json()
    assert len(page["items"]) == 50 and page["next_cursor"]
    connection.execute(text("PRAGMA ignore_check_constraints = ON"))
    connection.execute(text("UPDATE agent_runs SET status = 'future_status'"))
    assert get_as(HISTORY, params={"limit": 1}).json()["items"][0]["status"] == "unknown"


def test_invalid_paging_has_one_safe_error(workspace):
    get_as, _, _ = workspace
    for query in (
        "limit=0",
        "limit=51",
        "limit=1&limit=2",
        "cursor=a&cursor=b",
        "owner_id=private",
        "cursor=",
        "cursor=not-a-cursor",
        "cursor=" + "a" * 257,
    ):
        response = get_as(f"{HISTORY}?{query}")
        assert response.status_code == 422
        assert response.json() == {"detail": "Invalid request."}
        assert response.headers["cache-control"] == "no-store"


def test_cursor_rejects_bad_version_shape_timestamp_and_identity():
    instant = "2026-12-07T01:02:03.012345+00:00"
    identifier = str(uuid4())
    for content in (
        [2, instant, identifier],
        [True, instant, identifier],
        [1, instant],
        [1, "2026-13-07T01:02:03.012345+00:00", identifier],
        [1, instant.removesuffix("+00:00"), identifier],
        [1, instant, identifier.upper()],
        [1, instant, "not-a-uuid"],
    ):
        raw = json.dumps(content, separators=(",", ":")).encode()
        cursor = base64.urlsafe_b64encode(raw).decode().rstrip("=")
        with pytest.raises(ValueError, match="Invalid history cursor"):
            decode_history_cursor(cursor)
