import ipaddress
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from unittest.mock import Mock
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.schemas.inference_budget import SyntheticStageAPermit
from app.services.inference_budget import BudgetDenied
from scripts import groq_stage_a_offline_pilot as pilot


def permit_data(scope="synthetic-stage-a-12345678", relay="172.31.205.2", ca=b"synthetic-ca"):
    now = datetime.now(UTC)
    return {
        "enabled": True,
        "proof_kind": "synthetic-stage-a-tls-v1",
        "scope": scope,
        "run_id": str(uuid4()),
        "expires_at": now + timedelta(seconds=55),
        "stage": "investigation",
        "attempts": 1,
        "model": pilot.GROQ_MODEL,
        "tier": pilot.GROQ_TIER,
        "method": "POST",
        "path": pilot.REQUEST_PATH,
        "relay_ip": ipaddress.ip_address(relay),
        "relay_port": pilot.RELAY_PORT,
        "tls_name": pilot.STAGE_A_TLS_NAME,
        "ca_digest": sha256(ca).hexdigest(),
        "body_digest": sha256(pilot.stage_a_body()).hexdigest(),
        "configuration_digest": pilot.configuration_digest(scope),
        "input_token_bound": 3072,
        "output_token_cap": 512,
        "quota_observed_at": now,
        "minute_ends_at": now + timedelta(seconds=55),
        "day_ends_at": now + timedelta(hours=1),
        "remaining_minute_requests": 1,
        "remaining_day_requests": 1,
        "remaining_minute_tokens": 3584,
        "remaining_day_tokens": 3584,
    }


@pytest.mark.parametrize(
    "change",
    [
        {"enabled": False},
        {"body_digest": "0" * 64},
        {"configuration_digest": "0" * 64},
        {"ca_digest": "0" * 64},
        {"remaining_minute_requests": 0},
        {"remaining_day_requests": 0},
        {"remaining_minute_tokens": 3583},
        {"remaining_day_tokens": 3583},
        {"relay_ip": ipaddress.ip_address("8.8.8.8")},
    ],
)
def test_offline_proof_denies_invalid_final_wire(change):
    permit = SyntheticStageAPermit(**(permit_data() | change))
    with pytest.raises(BudgetDenied):
        pilot.verify_request(permit, pilot.stage_a_body(), b"synthetic-ca", datetime.now(UTC))


@pytest.mark.parametrize(
    "change",
    [
        {"path": "/incorrect"},
        {"model": "another-model"},
        {"tier": "auto"},
        {"tls_name": "api.groq.com"},
        {"attempts": 2},
        {"stage": "synthesis"},
        {"method": "GET"},
        {"output_token_cap": 513},
    ],
)
def test_offline_manifest_rejects_request_overrides(change):
    with pytest.raises(ValidationError):
        SyntheticStageAPermit(**(permit_data() | change))


def test_missing_permit_default_off_and_configured_key(monkeypatch):
    probe = Mock(side_effect=AssertionError("Attempted to use scratch storage"))
    monkeypatch.setattr(pilot, "_verified_scratch_identity", probe)
    monkeypatch.delenv("GROQ_STAGE_A_PERMIT_JSON", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    assert pilot.main([]) == pilot.main(["--offline"]) == 2
    monkeypatch.setenv("GROQ_API_KEY", "synthetic-placeholder")
    assert pilot.main(["--offline"]) == 2
    probe.assert_not_called()


def test_exact_bytes_expiry_and_stale_quota_are_authoritative():
    permit = SyntheticStageAPermit(**permit_data())
    now = datetime.now(UTC)
    body = pilot.stage_a_body()
    pilot.verify_request(permit, body, b"synthetic-ca", now)
    with pytest.raises(BudgetDenied):
        pilot.verify_request(permit, body + b" ", b"synthetic-ca", now)
    with pytest.raises(BudgetDenied):
        pilot.verify_request(permit, body, b"synthetic-ca", permit.expires_at)
    with pytest.raises(BudgetDenied):
        pilot.verify_request(
            permit.model_copy(update={"quota_observed_at": now - timedelta(seconds=61)}),
            body,
            b"synthetic-ca",
            now,
        )


def test_final_quota_proof_cannot_cross_utc_day():
    observed = datetime(2026, 12, 13, 23, 59, 45, tzinfo=UTC)
    deadline = observed + timedelta(seconds=45)
    permit = SyntheticStageAPermit(
        **(
            permit_data()
            | {
                "quota_observed_at": observed,
                "expires_at": deadline,
                "minute_ends_at": deadline,
                "day_ends_at": deadline,
            }
        )
    )
    pilot.verify_request(permit, pilot.stage_a_body(), b"synthetic-ca", observed)
    with pytest.raises(BudgetDenied):
        pilot.verify_request(
            permit, pilot.stage_a_body(), b"synthetic-ca", observed + timedelta(seconds=15)
        )


# Executed using docker exec stdin so the disposable PostgreSQL password is never an argument.
WORKER = r"""
import json, os, sys
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4
from urllib.parse import quote

import psycopg
from psycopg import sql
from sqlalchemy import inspect, select
from sqlalchemy.orm import sessionmaker

from app.db.base import Base
from app.models.agent_log import AgentRun, ToolCall
from app.models.inference_budget import (
    InferenceBudgetDay, InferenceBudgetReservation, InferenceBudgetState,
)
from app.models.model_usage import ModelCallAttempt
from app.models.principal import Principal
from app.models.work_order import WorkOrder
from app.schemas.inference_budget import ReservationRequest, SyntheticStageAPermit
from app.services import inference_budget as accounting
from app.services.inference_budget import BudgetDenied, BudgetReservations
from scripts import groq_stage_a_offline_pilot as pilot

data = json.load(sys.stdin)
mode = data['mode']
password = data['password']
name = 'maintenance_copilot_v2_canary_' + data['suffix']
role = 'maintenance_v2_canary'
assert len(data['suffix']) == 8 and all(ch in '0123456789abcdef' for ch in data['suffix'])
os.environ.update(
    GROQ_CANARY_SCRATCH_URL=f'postgresql+psycopg://{role}:{quote(password)}@127.0.0.1:15432/{name}',
    GROQ_CANARY_CLUSTER=data['cluster'], GROQ_CANARY_MARKER=data['marker'],
    GROQ_STAGE_A_FIXTURE_CA='/fixture/ca.pem',
)
pilot.verify_network_namespace()
if mode == 'create':
    with psycopg.connect(host='127.0.0.1', port=15432, user=role, dbname='postgres',
                         password=password, autocommit=True) as root:
        identity = root.execute(
            'SELECT current_database(),current_user,host(inet_server_addr()),'
            'inet_server_port(),system_identifier::text FROM pg_control_system()'
        ).fetchone()
        assert identity == ('postgres',role,'127.0.0.1',15432,data['cluster'])
        assert root.execute('SELECT 1 FROM pg_database WHERE datname=%s',(name,)).fetchone() is None
        root.execute(sql.SQL('CREATE DATABASE {}').format(sql.Identifier(name)))
        root.execute(sql.SQL('COMMENT ON DATABASE {} IS {}').format(
            sql.Identifier(name), sql.Literal(data['marker'])
        ))
        oid = root.execute(
            'SELECT oid::text FROM pg_database WHERE datname=%s', (name,)
        ).fetchone()[0]
    print(json.dumps({'name':name,'oid':oid}), flush=True)
    sys.exit(0)

os.environ['GROQ_CANARY_OID'] = data['oid']
if mode in {'run', 'crash_before', 'crash_after', 'expire_after', 'expire_during_tls',
            'fail_settlement'}:
    os.environ['GROQ_STAGE_A_PERMIT_JSON'] = json.dumps(data['permit'])
    def expire():
        clock = datetime.fromisoformat(data['permit']['expires_at'])
        class ExpiredClock:
            @staticmethod
            def now(_):
                return clock
        pilot.datetime = ExpiredClock
    if mode in {'crash_before', 'expire_after'}:
        authorize = BudgetReservations.authorize_dispatch
        def interrupted(*args, **kwargs):
            authorize(*args, **kwargs)
            if mode == 'crash_before':
                os._exit(71)
            expire()
        BudgetReservations.authorize_dispatch = interrupted
    elif mode == 'expire_during_tls':
        connect = pilot.FixtureConnection.connect
        def interrupted(self):
            connect(self)
            expire()
        pilot.FixtureConnection.connect = interrupted
    elif mode == 'crash_after':
        send = pilot.send_once
        def interrupted(*args, **kwargs):
            send(*args, **kwargs)
            os._exit(72)
        pilot.send_once = interrupted
    elif mode == 'fail_settlement':
        def fail(*args, **kwargs):
            raise BudgetDenied('Synthetic settlement failure')
        BudgetReservations.complete_dispatch = fail
    sys.exit(pilot.main(['--offline']))

engine = pilot._verified_scratch_identity()
sessions = sessionmaker(engine)
if mode == 'provision':
    assert not inspect(engine).get_table_names()
    tables = [table for table in Base.metadata.sorted_tables if not table.name.startswith('rag_')]
    Base.metadata.create_all(engine, tables=tables)
    permit = SyntheticStageAPermit.model_validate_json(json.dumps(data['permit']))
    policy = pilot.policy_for(permit.scope)
    today = datetime.now(UTC).date()
    with sessions.begin() as db:
        db.add(Principal(id=permit.run_id, issuer=pilot.VERSION, subject=permit.run_id,
                         role='operator', active=True))
        db.add(InferenceBudgetState(id=1, scope=policy.scope, policy_version=policy.version,
            per_run_usd=policy.per_run_usd, daily_usd=policy.daily_usd,
            lease_seconds=policy.lease_seconds, opening_utc_day=today,
            opening_evidence_ref=permit.evidence_reference(), outstanding_usd=Decimal(0)))
        db.flush()
        db.add(InferenceBudgetDay(budget_id=1, utc_day=today, settled_usd=Decimal(0)))
elif mode == 'cancel':
    permit = SyntheticStageAPermit.model_validate_json(json.dumps(data['permit']))
    from app.core.config import Settings
    settings = Settings.model_construct(
        app_env='test', llm_provider='groq', llm_model=pilot.GROQ_MODEL)
    budget = BudgetReservations(
        sessions, pilot.policy_for(permit.scope), settings, canary_permit=permit)
    budget.claim_canary_run(AgentRun(id=permit.run_id,thread_id=permit.run_id,
        owner_id=permit.run_id, checkpoint_backend='postgres', usage_accounting_version=1,
        user_query=pilot.QUESTION))
    def request():
        return ReservationRequest(
            run_id=permit.run_id,task_id=str(uuid4()),profile_version=pilot.VERSION,
            amount_usd=Decimal('0.003584'),input_token_bound=3072,output_token_cap=512)
    first = request()
    budget.reserve(first,'investigation')
    with sessions() as db:
        expiry = db.get(InferenceBudgetReservation, (first.run_id,first.task_id)).expires_at
    accounting._database_now = lambda _: expiry
    budget.cancel_expired_unsent(first.run_id,first.task_id)
    for clock in (expiry, permit.minute_ends_at, expiry + timedelta(days=1)):
        accounting._database_now = lambda _, stamp=clock: stamp
        try:
            budget.reserve(request(),'investigation')
        except BudgetDenied:
            pass
        else:
            raise AssertionError('Stage was reopened')
elif mode == 'status':
    with sessions() as db:
        budget = db.get(InferenceBudgetState, 1)
        assert not db.scalars(select(WorkOrder.id)).all()
        assert not db.scalars(select(ToolCall.id)).all()
        print(json.dumps({'runs':len(db.scalars(select(AgentRun.id)).all()),
            'attempts':len(db.scalars(select(ModelCallAttempt.task_id)).all()),
            'holds':[row.state for row in db.scalars(select(InferenceBudgetReservation))],
            'positive_exposure':budget.outstanding_usd > 0}))
else:
    raise AssertionError(mode)
engine.dispose()
"""
