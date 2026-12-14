import base64
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from unittest.mock import Mock
from uuid import uuid4

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.api import auth
from app.core.config import Settings
from app.core.privacy import minimize_payload
from app.db.base import Base
from app.db.session import get_db
from app.main import create_app
from app.models.agent_log import AgentRun
from app.models.principal import Principal

ISSUER = "https://auth.example.invalid"
AUDIENCE = "maintenance-copilot-api"


@pytest.fixture
def protected_api(monkeypatch):
    signing_key = Ed25519PrivateKey.generate()
    public = (
        base64.urlsafe_b64encode(signing_key.public_key().public_bytes_raw()).decode().rstrip("=")
    )
    key = jwt.PyJWK({"kty": "OKP", "crv": "Ed25519", "kid": "current", "x": public})
    monkeypatch.setattr(
        auth, "_jwks_client", lambda _: Mock(get_signing_keys=Mock(return_value=[key]))
    )
    monkeypatch.setattr(
        auth,
        "get_settings",
        lambda: Settings(
            auth_issuer=ISSUER,
            auth_jwks_url=ISSUER + "/api/auth/jwks",
            _env_file=None,
        ),
    )
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        poolclass=StaticPool,
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    now = datetime.now(UTC)
    with Session(engine) as database:
        database.add_all(
            [
                Principal(id="op", issuer=ISSUER, subject="operator", role="operator", active=True),
                Principal(id="peer", issuer=ISSUER, subject="peer", role="operator", active=True),
                Principal(
                    id="super", issuer=ISSUER, subject="supervisor", role="supervisor", active=True
                ),
                Principal(
                    id="off", issuer=ISSUER, subject="disabled", role="supervisor", active=False
                ),
            ]
        )
        database.flush()
        for run_id, owner, age_days in [
            ("own", "op", 0),
            ("other", "peer", 0),
            ("historical", None, 0),
            ("expired", "op", 31),
        ]:
            database.add(
                AgentRun(
                    id=run_id,
                    thread_id=run_id,
                    owner_id=owner,
                    user_query="Synthetic equipment investigation.",
                    started_at=now - timedelta(days=age_days),
                )
            )
        database.commit()
    runtime = Mock(side_effect=RuntimeError("Private upstream failure"))
    application = create_app(runtime_factory=runtime)
    database_requests = Mock()

    def database_session() -> Iterator[Session]:
        database_requests()
        with Session(engine) as database:
            yield database

    application.dependency_overrides[get_db] = database_session

    def token(**overrides):
        stamp = int(datetime.now(UTC).timestamp())
        subject = overrides.pop("sub", "operator")
        kid = overrides.pop("kid", "current")
        key_to_use = overrides.pop("signing_key", signing_key)
        claims = {
            "sub": subject,
            "iss": ISSUER,
            "aud": AUDIENCE,
            "iat": stamp,
            "exp": stamp + 90,
            "purpose": "api",
            **overrides,
        }
        return {
            "Authorization": "Bearer "
            + jwt.encode(
                claims,
                key_to_use,
                algorithm="EdDSA",
                headers={"kid": kid},
            )
        }

    try:
        with TestClient(application) as client:
            yield client, token, runtime, engine, database_requests
    finally:
        engine.dispose()


@pytest.mark.parametrize(
    "claims",
    [
        {"iss": "https://other.invalid"},
        {"aud": "other-api"},
        {"kid": "unknown"},
        {"sub": ""},
        {"exp": 1},
        {"iat": 1},
        {"purpose": "other"},
        {"run_id": "own"},
    ],
)
def test_invalid_tokens_never_open_a_database_session(protected_api, claims) -> None:
    client, token, runtime, _, db_requests = protected_api
    response = client.get("/agent/runs/own", headers=token(**claims))
    assert response.status_code == 401
    db_requests.assert_not_called()
    runtime.assert_not_called()


def test_recruiter_sessions_keep_the_same_account_separated_and_fail_closed(protected_api) -> None:
    client, token, runtime, engine, _ = protected_api
    now = datetime.now(UTC)
    with engine.begin() as db:
        db.exec_driver_sql("ATTACH DATABASE ':memory:' AS better_auth")
        db.exec_driver_sql(
            'CREATE TABLE better_auth.session (id TEXT, "userId" TEXT, '
            '"createdAt" TIMESTAMP, "expiresAt" TIMESTAMP)'
        )
        for sid, created in (
            ("recruiter-a", now),
            ("recruiter-b", now),
            ("expired", now - timedelta(minutes=31)),
        ):
            db.execute(
                text(
                    "INSERT INTO better_auth.session VALUES (:sid, 'recruiter', :created, :expires)"
                ),
                {"sid": sid, "created": created, "expires": now + timedelta(hours=1)},
            )
    with Session(engine) as db:
        db.add(
            Principal(
                id="demo-user",
                issuer=ISSUER,
                subject="recruiter",
                role="operator",
                active=True,
                recruiter_demo=True,
            )
        )
        db.commit()

    a = token(sub="recruiter", sid="recruiter-a")
    b = token(sub="recruiter", sid="recruiter-b")
    who = client.get("/auth/me", headers=a)
    assert who.json() == {
        "role": "operator",
        "can_start_investigation": False,
        "recruiter_demo": {"mode": "unselected", "revision": 0},
    }
    assert client.get("/agent/runs", headers=a).status_code == 409
    assert client.get("/auth/me", headers=token(sub="recruiter")).status_code == 401
    assert client.get("/auth/me", headers=token(sub="recruiter", sid="expired")).status_code == 401
    chooser = "/auth/demo-experience"
    for headers, mode in ((a, "operator"), (b, "supervisor_preview")):
        assert client.post(chooser, headers=headers, json={"mode": mode, "revision": 0}).json() == {
            "mode": mode,
            "revision": 1,
        }
    assert (
        client.post(chooser, headers=a, json={"mode": "supervisor", "revision": 1}).status_code
        == 422
    )
    assert (
        client.post(chooser, headers=token(), json={"mode": "operator", "revision": 0}).status_code
        == 403
    )

    run_a, run_b, unscoped = (str(uuid4()) for _ in range(3))
    with Session(engine) as db:
        for run_id, scope_id in ((run_a, "recruiter-a"), (run_b, "recruiter-b"), (unscoped, None)):
            db.add(
                AgentRun(
                    id=run_id,
                    thread_id=run_id,
                    checkpoint_backend="postgres",
                    owner_id="demo-user",
                    demo_session_id=scope_id,
                    user_query="Synthetic",
                )
            )
        db.commit()
    for run_id, other, sid in ((run_a, run_b, "recruiter-a"), (run_b, run_a, "recruiter-b")):
        scoped = token(sub="recruiter", sid=sid, demo_revision=1)
        response = client.get("/agent/runs", headers=scoped)
        assert response.status_code == 200
        assert [r["run_id"] for r in response.json()["items"]] == [run_id]
        assert client.get(f"/agent/runs/{other}", headers=scoped).status_code == 404
        assert client.get(f"/agent/runs/{unscoped}", headers=scoped).status_code == 404
        assert client.get("/assets/P-101/last-service", headers=scoped).status_code == 403
        assert (
            client.post(
                "/agent/investigations",
                headers=scoped,
                json={
                    "user_query": "Inspect P-101",
                    "asset_code": "P-101",
                },
            ).status_code
            == 403
        )
    assert client.get(f"/agent/runs/{run_a}", headers=token(sub="supervisor")).status_code == 404
    assert (
        client.post(
            f"/agent/runs/{run_a}/approval",
            headers=token(sub="recruiter", purpose="approval", run_id=run_a),
            json={"request_version": 1, "decision": "approved", "decision_reason": "Synthetic"},
        ).status_code
        == 403
    )

    switched = client.post(chooser, headers=a, json={"mode": "supervisor_preview", "revision": 1})
    assert switched.json() == {"mode": "supervisor_preview", "revision": 2}
    assert (
        client.post(chooser, headers=a, json={"mode": "operator", "revision": 1}).status_code == 409
    )
    assert (
        client.get(
            "/agent/runs", headers=token(sub="recruiter", sid="recruiter-a", demo_revision=1)
        ).status_code
        == 409
    )
    with engine.begin() as db:
        db.execute(text("DELETE FROM better_auth.session WHERE id='recruiter-a'"))
    assert (
        client.get(
            "/agent/runs", headers=token(sub="recruiter", sid="recruiter-a", demo_revision=2)
        ).status_code
        == 401
    )
    runtime.assert_not_called()


def test_missing_and_forged_tokens_cannot_reach_any_protected_service(protected_api) -> None:
    client, token, runtime, _, db_requests = protected_api
    for path in (
        "/auth/me",
        "/agent/runs",
        "/agent/runs/own",
        "/assets/P-101/last-service",
        "/assets/P-101/latest-temperature",
    ):
        assert client.get(path).status_code == 401
        assert (
            client.get(path, headers=token(signing_key=Ed25519PrivateKey.generate())).status_code
            == 401
        )
    db_requests.assert_not_called()
    runtime.assert_not_called()


def test_workspace_identity_uses_current_local_role_and_activation(protected_api) -> None:
    client, token, runtime, engine, _ = protected_api
    headers = token(role="supervisor")
    assert client.get("/agent/runs", headers=headers).json() == {"items": [], "next_cursor": None}
    response = client.get("/auth/me", headers=headers)
    assert response.status_code == 200
    assert response.json() == {"role": "operator", "can_start_investigation": True}
    assert response.headers["cache-control"] == "no-store"
    with Session(engine) as db:
        db.get(Principal, "op").role = "supervisor"
        db.commit()
    assert client.get("/auth/me", headers=headers).json() == {
        "role": "supervisor",
        "can_start_investigation": True,
    }
    with Session(engine) as db:
        db.get(Principal, "op").active = False
        db.commit()
    approval = token(sub="supervisor", purpose="approval", run_id="own")
    for path in ("/auth/me", "/agent/runs"):
        response = client.get(path, headers=headers)
        assert response.status_code == 403
        assert response.headers["cache-control"] == "no-store"
        assert client.get(path, headers=approval).status_code == 401
    runtime.assert_not_called()


def test_workspace_expected_role_only_narrows_verified_api_access(protected_api) -> None:
    client, token, runtime, engine, _ = protected_api
    headers = {**token(), "X-Workspace-Expected-Role": "supervisor"}
    for method, path in (
        ("GET", "/agent/runs"),
        ("GET", "/agent/runs/own"),
        ("POST", "/agent/investigations"),
    ):
        response = client.request(method, path, headers=headers, json={"user_query": "Check pump"})
        assert response.status_code == 409
        assert response.headers["X-Workspace-Context-Changed"] == "1"
        assert response.headers["Cache-Control"] == "no-store"
    with Session(engine) as db:
        db.get(Principal, "op").role = "supervisor"
        db.commit()
    assert client.get("/agent/runs", headers=headers).status_code == 200
    assert (
        client.get(
            "/agent/runs", headers={**token(), "X-Workspace-Expected-Role": "operator"}
        ).status_code
        == 409
    )
    assert client.get("/agent/runs", headers=token()).status_code == 200
    runtime.assert_not_called()


@pytest.mark.parametrize(
    ("subject", "run_id", "status"),
    [
        ("operator", "own", 503),
        ("operator", "other", 404),
        ("operator", "expired", 404),
        ("supervisor", "historical", 404),
        ("supervisor", "other", 503),
        ("disabled", "own", 403),
    ],
)
def test_scope_is_enforced_before_loading_graph(protected_api, subject, run_id, status) -> None:
    client, token, runtime, _, _ = protected_api
    response = client.get(f"/agent/runs/{run_id}", headers=token(sub=subject))
    assert response.status_code == status
    assert "Private upstream failure" not in response.text
    assert response.headers["Cache-Control"] == "no-store"
    assert runtime.call_count == int(status == 503)


def test_supervisor_must_prove_recent_totp_for_the_same_run(protected_api) -> None:
    client, token, runtime, engine, db_requests = protected_api
    request = {"request_version": 1, "decision": "approved", "decision_reason": "Synthetic review"}
    url = "/agent/runs/own/approval"
    assert client.post(url, headers=token(sub="supervisor"), json=request).status_code == 403
    assert (
        client.post(
            url, headers=token(sub="supervisor", purpose="approval", run_id="other"), json=request
        ).status_code
        == 403
    )
    db_requests.assert_not_called()
    assert (
        client.post(url, headers=token(purpose="approval", run_id="own"), json=request).status_code
        == 403
    )
    valid = token(sub="supervisor", purpose="approval", run_id="own")
    forged = {**request, "decided_by": "forged@example.invalid"}
    response = client.post(url, headers=valid, json=forged)
    assert response.status_code == 422
    assert "forged" not in response.text
    assert (
        client.post(
            "/agent/investigations",
            headers=token(),
            json={"user_query": "Check", "thread_id": "other"},
        ).status_code
        == 422
    )
    runtime.assert_not_called()
    assert client.post(url, headers=valid, json=request).status_code == 503
    with Session(engine) as database:
        database.get(Principal, "super").active = False
        database.commit()
    assert client.post(url, headers=valid, json=request).status_code == 403
    runtime.assert_called_once()


def test_log_formatter_withholds_credentials_and_exception_details() -> None:
    import logging
    import sys

    from app.core.logging import PrivacyFormatter

    try:
        raise RuntimeError("private exception content")
    except RuntimeError:
        record = logging.LogRecord(
            "m2.test",
            logging.ERROR,
            __file__,
            1,
            "password=fake-value %s",
            ("synthetic@example.invalid",),
            sys.exc_info(),
        )
    formatted = PrivacyFormatter().format(record)
    assert formatted.count("[redacted]") == 2
    assert "private exception content" not in formatted


def test_maintenance_payload_privacy_keeps_technical_fields() -> None:
    assert minimize_payload(
        {
            "technician": "Synthetic Technician",
            "finding": "Pump vibration increased; email tech@example.invalid",
            "nested": [{"note": "password=private-value bearing wear"}],
        }
    ) == {
        "technician": "[redacted]",
        "finding": "Pump vibration increased; email [redacted]",
        "nested": [{"note": "[redacted] bearing wear"}],
    }
