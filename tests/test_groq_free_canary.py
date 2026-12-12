import json
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from hashlib import sha256
from unittest.mock import Mock
from uuid import uuid4

import httpx
import pytest
from langchain_core.messages import ToolMessage
from langchain_core.utils.function_calling import convert_to_openai_tool
from langgraph.graph import END, START, StateGraph
from openai import APIConnectionError
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.agent.evidence import collect_tool_evidence
from app.agent.state import AgentState, create_initial_state
from app.agent.synthesis import bind_diagnosis_output, create_synthesize_diagnosis_node
from app.agent.tool_binding import bind_investigation_tools
from app.db.base import Base
from app.llm.groq_wire import GROQ_CHAT_URL, GROQ_MODEL, GROQ_TIER, diagnosis_response_format
from app.llm.provider import create_chat_model
from app.llm.usage import capture_response
from app.models.agent_log import AgentRun
from app.models.asset import Asset
from app.models.inference_budget import (
    InferenceBudgetDay,
    InferenceBudgetReservation,
    InferenceBudgetState,
)
from app.models.principal import Principal
from app.schemas.asset import AssetDetailsOutput
from app.schemas.inference_budget import ReservationRequest, SyntheticCanaryPermit
from app.services import inference_budget
from app.services.guarded_inference import GuardedInference, _Task, synthetic_configuration_digest
from app.services.inference_budget import BudgetDenied, BudgetReservations, BudgetUnavailable
from scripts import groq_free_canary as canary


def request(*, stage="A", endpoint=GROQ_CHAT_URL, **changes):
    body = {
        "model": GROQ_MODEL,
        "service_tier": GROQ_TIER,
        "reasoning_effort": "low",
        "include_reasoning": False,
        "stream": False,
        "max_completion_tokens": 512,
        "messages": [{"role": "user", "content": "Synthetic pump"}],
    }
    if stage == "A":
        body["tools"] = [{"type": "function", "function": {"name": canary.TOOL_NAME}}]
        body["parallel_tool_calls"] = False
    else:
        body["response_format"] = diagnosis_response_format()
    return httpx.Request("POST", endpoint, json=body | changes)


def test_opt_in_is_explicit_and_provider_key_is_rejected_before_db(monkeypatch, capsys):
    probe = Mock(side_effect=AssertionError("Database identity lookup is too early"))
    monkeypatch.setattr(canary, "verified_engine", probe)
    monkeypatch.setenv("APP_ENV", "test")
    assert canary.main([]) == 2
    with pytest.raises(
        canary.CanaryDenied,
        match="Explicit",
    ):
        canary.run_canary()
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("GROQ_CANARY_PERMIT_JSON", raising=False)
    with pytest.raises(canary.CanaryDenied, match="pre-provisioned"):
        canary.run_canary(synthetic=True)
    monkeypatch.setenv("GROQ_API_KEY", "irrelevant-synthetic-input")
    with pytest.raises(canary.CanaryDenied, match="Remove GROQ_API_KEY"):
        canary.run_canary(synthetic=True)
    probe.assert_not_called()
    assert "irrelevant-synthetic-input" not in capsys.readouterr().out


def test_final_switch_and_duplicate_stage_are_fail_closed():
    fixture = canary.CanaryFixture()
    with pytest.raises(canary.CanaryDenied, match="Final"):
        fixture(request())
    fixture.armed.set()
    assert fixture(request()).status_code == 200
    fixture.armed.clear()
    with pytest.raises(canary.CanaryDenied, match="Final"):
        fixture(request(stage="B"))
    fixture.armed.set()
    with pytest.raises(canary.CanaryDenied, match="Stage B"):
        fixture(request())
    assert fixture(request(stage="B")).status_code == 200
    with pytest.raises(canary.CanaryDenied, match="Final"):
        fixture(request(stage="B"))
    assert len(fixture.receipts) == 2


def test_parallel_send_is_rejected():
    fixture = canary.CanaryFixture(armed=True)
    with fixture.lock, ThreadPoolExecutor(max_workers=1) as worker:
        with pytest.raises(canary.CanaryDenied, match="Concurrent"):
            worker.submit(fixture, request()).result(timeout=3)
    assert not fixture.receipts


@pytest.mark.parametrize(
    "overrides",
    [
        {"endpoint": "https://wrong.invalid/openai/v1/chat/completions"},
        {"model": "unapproved"},
        {"service_tier": "auto"},
        {"reasoning_effort": "high"},
        {"include_reasoning": True},
        {"stream": True},
        {"parallel_tool_calls": True},
        {"max_completion_tokens": 513},
        {"messages": [{"role": "user", "content": "a" * canary.MAX_BODY_BYTES}]},
    ],
)
def test_final_canary_envelope_rejects_overrides(overrides):
    fixture = canary.CanaryFixture(armed=True)
    with pytest.raises(canary.CanaryDenied):
        fixture(request(**overrides))
    assert not fixture.receipts


@pytest.mark.parametrize("schema", [None, {"type": "json_object"}])
def test_synthesis_requires_complete_strict_schema(schema):
    fixture = canary.CanaryFixture(armed=True)
    fixture(request())
    with pytest.raises(canary.CanaryDenied, match="strict diagnosis"):
        fixture(request(stage="B", response_format=schema))
    assert len(fixture.receipts) == 1


def test_scratch_gate_refuses_existing_v2_test_before_connecting(monkeypatch):
    connect = Mock(side_effect=AssertionError("Wrong database must not connect"))
    monkeypatch.setenv(
        "GROQ_CANARY_SCRATCH_URL",
        "postgresql+psycopg://maintenance_v2_test:fixture@127.0.0.1:15432/maintenance_copilot_v2_test",
    )
    monkeypatch.setenv("GROQ_CANARY_CLUSTER", "123")
    monkeypatch.setenv("GROQ_CANARY_OID", "456")
    monkeypatch.setenv("GROQ_CANARY_MARKER", "groq-canary:" + "a" * 32)
    monkeypatch.setattr(canary, "create_engine", connect)
    with pytest.raises(canary.CanaryDenied, match="Disposable PostgreSQL target"):
        canary.verified_engine()
    connect.assert_not_called()


ASSET_FIXTURE = {
    "id": 1,
    "asset_code": canary.ASSET_CODE,
    "name": "Synthetic canary pump",
    "asset_type": "pump",
    "status": "operational",
    "criticality": "low",
    "location": "Synthetic test",
}
ASSET_OUTPUT = AssetDetailsOutput(
    **ASSET_FIXTURE,
    manufacturer=None,
    model_number=None,
    installation_date=None,
    description=None,
    parent_asset_code=None,
).model_dump(mode="json")


def new_permit(settings, tools, **changes):
    expiry = datetime.now(UTC) + timedelta(minutes=5)
    return SyntheticCanaryPermit(
        **(
            {
                "enabled": True,
                "proof_kind": "synthetic-wire-v1",
                "scope": settings.llm_budget_policy.scope,
                "run_id": str(uuid4()),
                "expires_at": expiry,
                "quota_window_ends_at": expiry,
                "available_requests": 2,
                "available_tokens": 8000,
                "stages": ("investigation", "synthesis"),
                "model": GROQ_MODEL,
                "endpoint": GROQ_CHAT_URL,
                "tier": GROQ_TIER,
                "configuration_digest": synthetic_configuration_digest(
                    settings, settings.llm_price_profiles[0], tools
                ),
                "investigation_body_digest": "a" * 64,
                "synthesis_body_digest": "b" * 64,
                "input_token_bound": 3072,
                "output_token_cap": 512,
                "combined_token_bound": 7168,
            }
            | changes
        )
    )


@pytest.mark.parametrize("transport_type", [httpx.HTTPTransport, httpx.MockTransport])
def test_canary_permit_never_approves_nonexact_mock_transport(transport_type):
    settings = canary._settings(datetime.now(UTC).date(), "synthetic-canary-00000001")

    class UnapprovedTransport(transport_type):
        def __init__(self):
            self.handle_request = Mock(side_effect=AssertionError("Unexpected dispatch"))

    transport = UnapprovedTransport()
    guard = GuardedInference(settings, Mock(), transport, canary_permit=new_permit(settings, ()))
    with pytest.raises(BudgetUnavailable):
        guard.approved()
    transport.handle_request.assert_not_called()


@pytest.mark.parametrize(
    "fault", ["disabled", "expired", "run", "config", "payload", "stage", "window"]
)
def test_final_bound_permit_rejects_before_reservation(fault):
    settings = canary._settings(datetime.now(UTC).date(), "synthetic-canary-00000001")
    tools = tuple(json.loads(request().content)["tools"])
    wire = request()
    permit = new_permit(settings, tools, investigation_body_digest=sha256(wire.content).hexdigest())
    expired = datetime.now(UTC) - timedelta(seconds=1)
    change = {
        "disabled": {"enabled": False},
        "expired": {"expires_at": expired},
        "config": {"configuration_digest": "0" * 64},
        "payload": {"investigation_body_digest": "0" * 64},
        "window": {"quota_window_ends_at": expired},
    }.get(fault, {})
    permit = permit.model_copy(update=change)
    probe = Mock()
    guard = GuardedInference(
        settings, Mock(), httpx.MockTransport(probe), groq_tools=tools, canary_permit=permit
    )
    budget = Mock()
    guard.budget = budget
    profile, price = guard.approved()
    task = _Task(
        str(uuid4()) if fault == "run" else permit.run_id,
        str(uuid4()),
        "synthesis" if fault == "stage" else "investigation",
        profile,
        price,
    )
    guard._task.set(task)
    with pytest.raises(BudgetDenied):
        guard.handle_request(wire)
    budget.reserve.assert_not_called()
    probe.assert_not_called()


def test_expiry_after_authorization_still_prevents_transport(monkeypatch):
    settings = canary._settings(datetime.now(UTC).date(), "synthetic-canary-00000001")
    wire = request()
    tools = tuple(json.loads(wire.content)["tools"])
    permit = new_permit(settings, tools, investigation_body_digest=sha256(wire.content).hexdigest())
    probe = Mock()
    guard = GuardedInference(
        settings, Mock(), httpx.MockTransport(probe), groq_tools=tools, canary_permit=permit
    )
    profile, price = guard.approved()
    guard._task.set(_Task(permit.run_id, str(uuid4()), "investigation", profile, price))
    clock = Mock()
    clock.now.side_effect = [permit.expires_at - timedelta(seconds=1), permit.expires_at]
    monkeypatch.setattr("app.services.guarded_inference.datetime", clock)
    guard.budget = Mock()
    with pytest.raises(BudgetDenied, match="Final request"):
        guard.handle_request(wire)
    guard.budget.authorize_dispatch.assert_called_once()
    probe.assert_not_called()


@pytest.fixture
def scratch_engine():
    if os.environ.get("RUN_GROQ_CANARY_POSTGRES_TESTS") != "1":
        pytest.skip("Requires a fresh canary scratch database.")
    engine = canary._verified_scratch_identity()
    try:
        from sqlalchemy import inspect

        assert not inspect(engine).get_table_names()
        # Test-only empty catalog fixture, no Alembic or checkpoint migrations.
        tables = [
            table for table in Base.metadata.sorted_tables if not table.name.startswith("rag_")
        ]
        Base.metadata.create_all(engine, tables=tables)
        yield engine
    finally:
        engine.dispose()


def provision(engine, permit):
    sessions = sessionmaker(engine)
    today = datetime.now(UTC).date()
    policy = canary._settings(today, permit.scope).llm_budget_policy
    owner = str(uuid4())
    with sessions.begin() as db:
        db.add(Principal(id=owner, issuer="synthetic-canary", subject=owner, role="operator"))
        db.add(Asset(**ASSET_FIXTURE))
        db.add(
            InferenceBudgetState(
                id=1,
                scope=permit.scope,
                policy_version=policy.version,
                per_run_usd=policy.per_run_usd,
                daily_usd=policy.daily_usd,
                lease_seconds=policy.lease_seconds,
                opening_evidence_ref=permit.evidence_reference(),
                opening_utc_day=today,
                outstanding_usd=Decimal(0),
            )
        )
        db.flush()
        db.add(InferenceBudgetDay(budget_id=1, utc_day=today, settled_usd=Decimal(0)))
    return sessions, owner


def prepare_wire_digests(settings, tool):
    # Preparation captures SDK wire bytes in a mock separate from the authorized run.
    digests = []
    fixture = canary.CanaryFixture(armed=True)

    def capture(wire):
        digests.append(sha256(wire.content).hexdigest())
        return fixture(wire)

    guard = GuardedInference(
        settings, Mock(), httpx.MockTransport(capture), groq_tools=(convert_to_openai_tool(tool),)
    )
    guard.budget = Mock()
    guard.budget.complete_dispatch.return_value = False
    with httpx.Client(
        transport=guard, trust_env=False, event_hooks={"response": [capture_response]}
    ) as client:
        model = create_chat_model(settings, http_client=client, guarded=guard.approved())
        selection = bind_investigation_tools(model, [tool])

        def investigate(state):
            reply = guard.invoke(state["run_id"], "investigation", selection, state["messages"])
            result = ToolMessage(
                name=canary.TOOL_NAME,
                tool_call_id=reply.tool_calls[0]["id"],
                content=json.dumps(tool.invoke({"asset_code": canary.ASSET_CODE})),
            )
            return {
                "messages": [reply, result.model_copy(update={"name": None})],
                "evidence_ledger": collect_tool_evidence(result),
            }

        graph = StateGraph(AgentState)
        graph.add_node("tool_call", investigate)
        graph.add_node(
            "diagnosis",
            create_synthesize_diagnosis_node(
                bind_diagnosis_output(model),
                model_invoker=guard.invoke,
            ),
        )
        graph.add_edge(START, "tool_call")
        graph.add_edge("tool_call", "diagnosis")
        graph.add_edge("diagnosis", END)
        graph.compile().invoke(create_initial_state(canary.QUESTION, canary.ASSET_CODE))
    return digests


@pytest.mark.parametrize(
    "fault",
    [
        "success",
        "429",
        "503",
        "timeout",
        "malformed",
        "missing",
        "inconsistent",
        "tool",
        "audit",
        "quota",
    ],
)
def test_canary_uses_two_mock_sends_and_durable_settlement(monkeypatch, scratch_engine, fault):
    blocked = Mock(side_effect=AssertionError("A real HTTP transport was used"))
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", blocked)
    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", blocked)
    monkeypatch.setenv("OPENAI_BASE_URL", "https://override.invalid")
    today = datetime.now(UTC).date()
    settings = canary._settings(today, "synthetic-canary-00000001")
    prepared = canary.canary_tool(lambda **_: ASSET_OUTPUT)
    a, b = prepare_wire_digests(canary._settings(today, canary.POLICY.scope), prepared)
    permit = new_permit(
        settings,
        (convert_to_openai_tool(prepared),),
        investigation_body_digest=a,
        synthesis_body_digest=b,
        available_requests=1 if fault == "quota" else 2,
    )
    sessions, _ = provision(scratch_engine, permit)
    monkeypatch.setenv("GROQ_CANARY_PERMIT_JSON", permit.model_dump_json())
    monkeypatch.setattr(canary, "verified_engine", lambda: canary._verified_scratch_identity())
    # Real M5 PostgreSQL transactions with an in-memory graph adapter and no checkpoints.
    monkeypatch.setattr(canary, "PostgresAgentGraph", lambda graph, _: graph)
    calls = []
    reply = canary.CanaryFixture.__call__

    def fixture(self, wire):
        calls.append(wire)
        if fault == "timeout":
            raise httpx.ReadTimeout("Synthetic timeout", request=wire)
        response = reply(self, wire)
        body = response.json()
        if fault in {"429", "503"}:
            return httpx.Response(int(fault), json=body)
        if fault == "malformed":
            return httpx.Response(200, json={"choices": [None]})
        if fault == "missing":
            del body["usage"]
        if fault == "inconsistent":
            body["usage"]["total_tokens"] += 1
        if fault == "tool":
            body["choices"][0]["message"]["tool_calls"][0]["function"]["arguments"] = "{}"
        return httpx.Response(200, json=body)

    monkeypatch.setattr(canary.CanaryFixture, "__call__", fixture)
    audit = Mock(wraps=canary.record_tool_call)
    monkeypatch.setattr(canary, "record_tool_call", audit)
    if fault == "quota":
        with pytest.raises(BudgetDenied, match="permit"):
            canary.run_canary(synthetic=True)
        assert not calls
        with sessions() as db:
            assert db.scalar(select(AgentRun.id)) is None
            assert db.scalar(select(InferenceBudgetReservation.run_id)) is None
        blocked.assert_not_called()
        return
    if fault != "success":
        if fault == "audit":
            audit.side_effect = lambda *_: None
        expected = (
            APIConnectionError
            if fault == "audit"
            else canary.CanaryDenied
            if fault == "tool"
            else BudgetDenied
        )
        with pytest.raises(expected) as error:
            canary.run_canary(synthetic=True)
        assert len(calls) == 1
        with sessions() as db:
            hold = db.scalars(select(InferenceBudgetReservation)).one()
            assert hold.state == ("settled" if fault in {"tool", "audit"} else "unresolved")
        if fault == "audit":
            assert isinstance(error.value.__cause__, BudgetDenied)
            assert "verified investigation" in str(error.value.__cause__)
        blocked.assert_not_called()
        return
    result = canary.run_canary(synthetic=True)
    assert result["mode"] == "synthetic_only"
    assert result["outcome"] == "insufficient_evidence"
    assert result["work_orders"] == 0 and result["settled"] == 2
    assert result["reserved_tokens"] == 7168
    assert [receipt["stage"] for receipt in result["sends"]] == ["tool_call", "strict_diagnosis"]
    assert all(receipt["mock_input_tokens"] <= 3072 for receipt in result["sends"])
    audit.assert_called_once()
    blocked.assert_not_called()
    with pytest.raises(BudgetDenied, match="already been claimed"):
        canary.run_canary(synthetic=True)


def test_postgres_canary_run_and_stage_are_single_use(scratch_engine, monkeypatch):
    settings = canary._settings(datetime.now(UTC).date(), "synthetic-canary-00000001")
    permit = new_permit(settings, ())
    sessions, owner = provision(scratch_engine, permit)
    service = BudgetReservations(
        sessions, settings.llm_budget_policy, settings, canary_permit=permit
    )
    replica = BudgetReservations(
        sessions, settings.llm_budget_policy, settings, canary_permit=permit
    )

    def run(run_id):
        return AgentRun(
            id=run_id,
            thread_id=run_id,
            owner_id=owner,
            checkpoint_backend="postgres",
            usage_accounting_version=1,
            user_query=canary.QUESTION,
        )

    def claim(candidate):
        try:
            candidate.claim_canary_run(run(permit.run_id))
        except BudgetDenied:
            return False
        return True

    with ThreadPoolExecutor(2) as workers:
        results = list(workers.map(claim, (service, replica)))
    assert results.count(True) == 1
    claimed = (service, replica)[results.index(True)]
    with pytest.raises(BudgetDenied, match="permit"):
        claimed.claim_canary_run(run(str(uuid4())))
    another = new_permit(settings, ())
    forged = BudgetReservations(
        sessions, settings.llm_budget_policy, settings, canary_permit=another
    )
    with pytest.raises(BudgetDenied, match="permit"):
        forged.claim_canary_run(run(another.run_id))

    def reserve():
        req = ReservationRequest(
            run_id=permit.run_id,
            task_id=str(uuid4()),
            profile_version=canary.PRICE_VERSION,
            amount_usd=Decimal("0.003584"),
            input_token_bound=3072,
            output_token_cap=512,
        )
        try:
            claimed.reserve(req, "investigation")
        except BudgetDenied:
            return None
        return req

    with ThreadPoolExecutor(2) as workers:
        pending = [workers.submit(reserve) for _ in range(2)]
    accepted = [req for future in pending if (req := future.result()) is not None]
    [first] = accepted
    with sessions() as db:
        expiry = db.get(InferenceBudgetReservation, (first.run_id, first.task_id)).expires_at
    monkeypatch.setattr(inference_budget, "_database_now", lambda _: expiry)
    claimed.cancel_expired_unsent(first.run_id, first.task_id)
    assert reserve() is None
    monkeypatch.setattr(inference_budget, "_database_now", lambda _: permit.quota_window_ends_at)
    assert reserve() is None
    monkeypatch.setattr(inference_budget, "_database_now", lambda _: expiry + timedelta(days=1))
    assert reserve() is None
    assert not claim(replica)
