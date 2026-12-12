import asyncio
import json
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from threading import Event
from unittest.mock import Mock
from uuid import uuid4

import httpx
import pytest
from langchain_core.runnables import RunnableLambda
from langgraph.graph import END, START, StateGraph
from openai import APIConnectionError, APIStatusError, APITimeoutError
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.agent.postgres_checkpoint import checkpoint_saver, connect_checkpoint
from app.agent.runtime import open_agent_runtime
from app.agent.state import AgentState, AgentStatus, create_initial_state
from app.agent.synthesis import bind_diagnosis_output
from app.core.config import Settings
from app.db.session import create_database_engine
from app.llm.provider import create_chat_model
from app.llm.usage import ProviderUsage, capture_response
from app.models.agent_log import AgentRun
from app.models.approval_resume import ApprovalResumeJob
from app.models.asset import Asset
from app.models.inference_budget import (
    InferenceBudgetDay,
    InferenceBudgetReservation,
    InferenceBudgetState,
)
from app.models.model_usage import ModelCallAttempt
from app.models.principal import Principal
from app.schemas.agent_api import AgentApprovalDecisionRequest, AgentInvestigationStartRequest
from app.schemas.hitl import WorkOrderApprovalInterrupt
from app.schemas.inference_budget import GuardedInferenceProfile
from app.schemas.model_usage import COUNTER_VERSION, PriceProfile
from app.services import durable_approvals, inference_budget
from app.services.agent_workflows import start_agent_investigation
from app.services.exceptions import AgentWorkflowExecutionError
from app.services.guarded_inference import GuardedInference
from app.services.inference_budget import BudgetDenied, BudgetReservations, BudgetUnavailable
from app.services.work_orders import propose_work_order
from tests.test_m3_postgres import _graph as approval_fixture_graph
from tests.test_m3_postgres import _proposal_request as approval_fixture_request
from tests.test_m5_budget_postgres import SYNTHETIC_POLICY, make_request, verified_scratch_url

SNAPSHOT = "synthetic-model-snapshot"
PRICE_VERSION = "synthetic-guarded-v1"
ABSTENTION = {
    "asset_code": None,
    "outcome": "insufficient_evidence",
    "summary": "Synthetic evidence is insufficient.",
    "confidence": "low",
    "confidence_rationale": "No reliable tool evidence.",
    "likely_causes": [],
    "evidence": [],
    "recommended_actions": [],
    "safety_notes": ["Obtain appropriate evidence."],
    "abstention_reason": "No source was consulted.",
}


def guarded_settings(provider="openai", **overrides):
    azure = provider == "azure_openai"
    price = PriceProfile.model_validate(
        {
            "version": PRICE_VERSION,
            "effective_on": "2020-01-01",
            "provider": provider,
            "source": "https://azure.microsoft.com/en-us/pricing/details/azure-openai/"
            if azure
            else "https://developers.openai.com/api/docs/pricing",
            "model": SNAPSHOT,
            "tier": "default",
            "deployment": "synthetic-deployment" if azure else None,
            "region": "synthetic-region" if azure else None,
            "sku": "synthetic-sku" if azure else None,
            "input_usd_per_million": "1000",
            "output_usd_per_million": "1000",
            "cache_read_usd_per_million": "1000",
            "cache_write_usd_per_million": "0",
            "cache_write_mode": "surcharge",
        }
    )
    return Settings(
        **{
            "_env_file": None,
            "app_env": "test",
            "llm_provider": provider,
            "llm_model": SNAPSHOT,
            "openai_api_key": SecretStr("mock-transport-only"),
            "azure_openai_api_key": SecretStr("mock-transport-only"),
            "azure_openai_endpoint": "https://synthetic.openai.azure.com" if azure else None,
            "azure_openai_deployment": price.deployment,
            "azure_openai_billing_region": price.region,
            "azure_openai_billing_sku": price.sku,
            "llm_max_retries": 5,
            "llm_price_profiles": [price],
            "llm_budget_policy": SYNTHETIC_POLICY,
            "llm_guarded_profile": GuardedInferenceProfile(
                price_version=PRICE_VERSION,
                approval_through=date(2099, 1, 1),
                input_token_ceiling=60,
                output_token_cap=30,
                max_request_bytes=80_000,
                inference_deadline_seconds=120,
            ),
            **overrides,
        }
    )


def response(request, *, missing=False, model=SNAPSHOT):
    payload = json.loads(request.content)
    result = {
        "id": "synthetic-response",
        "model": model,
        "service_tier": "default",
        "created": 0,
        "object": "chat.completion",
        "choices": [
            {
                "index": 0,
                "finish_reason": "stop",
                "message": {
                    "role": "assistant",
                    "content": json.dumps(ABSTENTION)
                    if "response_format" in payload
                    else "Synthetic evidence only.",
                },
            }
        ],
    }
    if not missing:
        result["usage"] = {"prompt_tokens": 8, "completion_tokens": 3, "total_tokens": 11}
    return httpx.Response(200, json=result)


def probe(guard, binding):
    run_id = str(uuid4())

    def node(state):
        guard.invoke(state["run_id"], "investigation", binding, state["messages"])
        return {}

    builder = StateGraph(AgentState)
    builder.add_node("call_model", node)
    builder.add_edge(START, "call_model")
    builder.add_edge("call_model", END)
    return builder.compile().invoke(create_initial_state("Synthetic case", run_id=run_id))


@pytest.mark.parametrize("provider", ["openai", "azure_openai"])
@pytest.mark.parametrize("structured", [False, True])
@pytest.mark.parametrize("status", [429, 307])
def test_sdk_guard_sends_actual_cap_once_with_no_retry_or_redirect(provider, structured, status):
    calls = []
    config = guarded_settings(provider)

    def handler(request):
        calls.append(request)
        return httpx.Response(
            status,
            headers={"location": "https://must-not-follow.invalid/", "retry-after": "0.001"},
            json={"error": {"message": "Synthetic failure"}},
        )

    guard = GuardedInference(config, Mock(), httpx.MockTransport(handler))
    guard.budget = Mock(spec=BudgetReservations)
    with httpx.Client(
        transport=guard,
        follow_redirects=False,
        trust_env=False,
        event_hooks={"response": [capture_response]},
    ) as client:
        sdk = create_chat_model(config, http_client=client, guarded=guard.approved())
        assert sdk.root_client.max_retries == 0
        assert sdk.root_async_client.max_retries == 0
        binding = bind_diagnosis_output(sdk) if structured else sdk
        with pytest.raises(APIStatusError):
            probe(guard, binding)
    [sent] = calls
    payload = json.loads(sent.content)
    assert payload["max_completion_tokens"] == 30 and payload["service_tier"] == "default"
    assert ("response_format" in payload) is structured
    reservation = guard.budget.reserve.call_args.args[0]
    assert reservation.amount_usd == Decimal("0.09")
    guard.budget.authorize_dispatch.assert_called_once()
    guard.budget.complete_dispatch.assert_called_once()


@pytest.mark.parametrize(
    "changes",
    [
        {"max_completion_tokens": 31},
        {"model": "other"},
        {"service_tier": "other"},
        {"n": 2},
        {"stream": True},
        {"previous_response_id": "unbounded"},
    ],
)
def test_final_payload_mismatch_stops_before_reserving_or_sending(changes):
    mock = Mock(side_effect=AssertionError("Fixture transport must not be called"))
    config = guarded_settings()
    guard = GuardedInference(config, Mock(), httpx.MockTransport(mock))
    guard.budget = Mock(spec=BudgetReservations)
    with httpx.Client(transport=guard, follow_redirects=False) as client:

        def send(_):
            return client.post(
                "https://api.openai.com/v1/chat/completions",
                json={
                    "model": SNAPSHOT,
                    "service_tier": "default",
                    "max_completion_tokens": 30,
                    "messages": [{"role": "user", "content": "Synthetic case"}],
                    **changes,
                },
            )

        with pytest.raises(BudgetDenied):
            probe(guard, RunnableLambda(send))
    guard.budget.reserve.assert_not_called()
    mock.assert_not_called()


def test_second_transport_invocation_cannot_spend_the_same_authorization():
    fixture = Mock(side_effect=response)
    guard = GuardedInference(guarded_settings(), Mock(), httpx.MockTransport(fixture))
    guard.budget = Mock(spec=BudgetReservations)
    with httpx.Client(transport=guard, event_hooks={"response": [capture_response]}) as client:

        def send_twice(_):
            body = {
                "model": SNAPSHOT,
                "service_tier": "default",
                "max_completion_tokens": 30,
                "messages": [{"role": "user", "content": "Synthetic case"}],
            }
            client.post("https://api.openai.com/v1/chat/completions", json=body)
            client.post("https://api.openai.com/v1/chat/completions", json=body)

        with pytest.raises(BudgetDenied, match="no unused guarded dispatch"):
            probe(guard, RunnableLambda(send_twice))
    fixture.assert_called_once()
    guard.budget.authorize_dispatch.assert_called_once()
    guard.budget.complete_dispatch.assert_called_once()


@pytest.mark.parametrize(
    "changes",
    [
        {"app_env": "production"},
        {"llm_budget_policy": None},
        {"llm_price_profiles": []},
        {"llm_model": "other"},
        {"llm_guarded_profile": None},
    ],
)
def test_unapproved_configuration_fails_closed(changes):
    mock = Mock()
    guard = GuardedInference(guarded_settings(**changes), Mock(), httpx.MockTransport(mock))
    with pytest.raises(BudgetUnavailable):
        guard.approved()
    mock.assert_not_called()


def test_malformed_inference_settings_leave_app_configuration_available(monkeypatch):
    fixture = guarded_settings()
    for name in ("LLM_BUDGET_POLICY", "LLM_GUARDED_PROFILE", "LLM_PRICE_PROFILES"):
        monkeypatch.setenv(name, "{invalid fixture JSON")
    settings = Settings(_env_file=None, app_env="test")
    assert settings.llm_budget_policy is None and settings.llm_guarded_profile is None
    assert settings.llm_price_profiles == []
    mock = Mock()
    with pytest.raises(BudgetUnavailable):
        GuardedInference(settings, Mock(), httpx.MockTransport(mock)).approved()
    monkeypatch.setenv("LLM_BUDGET_POLICY", fixture.llm_budget_policy.model_dump_json())
    assert Settings(_env_file=None).llm_budget_policy == fixture.llm_budget_policy
    mock.assert_not_called()


def test_azure_price_must_match_configured_billable_model_and_deployment():
    fixture = Mock()
    config = guarded_settings("azure_openai", llm_model="other-snapshot")
    with pytest.raises(BudgetUnavailable, match="approved tariff"):
        GuardedInference(config, Mock(), httpx.MockTransport(fixture)).approved()
    fixture.assert_not_called()


def test_guarded_async_sdk_has_no_outbound_transport():
    fixture = Mock()
    config = guarded_settings()
    guard = GuardedInference(config, Mock(), httpx.MockTransport(fixture))
    with httpx.Client(transport=guard) as client:
        sdk = create_chat_model(config, http_client=client, guarded=guard.approved())

        async def try_async():
            try:
                with pytest.raises(APIConnectionError) as error:
                    await sdk.ainvoke("Synthetic fixture")
                assert "Asynchronous guarded inference is not enabled" in str(error.value.__cause__)
            finally:
                await sdk.root_async_client.close()

        asyncio.run(try_async())
    fixture.assert_not_called()


@pytest.fixture(scope="module")
def guarded_scratch():
    if os.environ.get("RUN_M5_GUARDED_POSTGRES_TESTS") != "1":
        pytest.skip("Requires a fresh, identity-checked M5 guarded scratch database.")
    url = verified_scratch_url()
    engine = create_database_engine(url)
    sessions = sessionmaker(engine)
    owner = str(uuid4())
    today = datetime.now(UTC).date()
    with sessions.begin() as db:
        assert db.get(InferenceBudgetState, 1) is None
        db.add(Principal(id=owner, issuer="synthetic", subject=owner, role="operator", active=True))
        policy = SYNTHETIC_POLICY
        db.add(
            InferenceBudgetState(
                id=1,
                scope=policy.scope,
                policy_version=policy.version,
                per_run_usd=policy.per_run_usd,
                daily_usd=policy.daily_usd,
                lease_seconds=policy.lease_seconds,
                opening_utc_day=today,
                opening_evidence_ref="synthetic-guarded-scratch",
                outstanding_usd=Decimal(0),
            )
        )
        db.flush()
        db.add(InferenceBudgetDay(budget_id=1, utc_day=today, settled_usd=Decimal(0)))
    with connect_checkpoint(url) as db:
        db.execute("CREATE SCHEMA langgraph_checkpoints")
        checkpoint_saver(db).setup()
    try:
        yield (sessions, owner, today), url
    finally:
        engine.dispose()


def ledger_rows(sessions, run_id):
    with sessions() as db:
        return list(db.scalars(select(ModelCallAttempt).where(ModelCallAttempt.run_id == run_id)))


@pytest.mark.parametrize("provider", ["openai", "azure_openai"])
def test_actual_runtime_settles_both_paths_and_retains_safe_abstention(guarded_scratch, provider):
    scratch, url = guarded_scratch
    sessions, owner, _ = scratch
    config = guarded_settings(provider, database_url=url, langgraph_checkpoint_backend="postgres")
    requests = []

    def handler(request):
        requests.append(json.loads(request.content))
        return response(request)

    with open_agent_runtime(
        config, session_factory=sessions, fixture_transport=httpx.MockTransport(handler)
    ) as runtime:
        with sessions() as db:
            result = start_agent_investigation(
                db,
                runtime.graph,
                AgentInvestigationStartRequest(user_query="Synthetic case"),
                owner_id=owner,
                checkpoint_backend="postgres",
                usage_accounting_version=COUNTER_VERSION,
            )
    assert result.status == "abstained" and result.work_order_proposal is None
    assert len(requests) == 2 and "response_format" in requests[1] and "tools" in requests[0]
    rows = ledger_rows(sessions, result.run_id)
    assert {row.purpose for row in rows} == {"investigation", "synthesis"}
    assert all(
        row.provider_attempts == 1 and row.estimated_cost_usd == Decimal("0.011") for row in rows
    )
    with pytest.raises(BudgetDenied, match="cannot be settled"):
        BudgetReservations(sessions, SYNTHETIC_POLICY, config).complete_dispatch(
            result.run_id,
            rows[0].task_id,
            [
                ProviderUsage(
                    model=SNAPSHOT, tier="default", input_tokens=8, output_tokens=3, total_tokens=11
                )
            ],
            returned=True,
            price=config.llm_price_profiles[0],
        )
    with sessions() as db:
        reservations = list(
            db.scalars(
                select(InferenceBudgetReservation).where(
                    InferenceBudgetReservation.run_id == result.run_id
                )
            )
        )
        assert len(reservations) == 2 and all(row.state == "settled" for row in reservations)
        assert db.get(AgentRun, result.run_id).model_calls == 2
        assert db.get(InferenceBudgetState, 1).outstanding_usd == 0


@pytest.mark.parametrize("failure", ["timeout", "missing", "restart"])
def test_uncertain_dispatch_retains_its_hold_and_checkpoint_cannot_resend(
    guarded_scratch, failure, monkeypatch
):
    scratch, url = guarded_scratch
    sessions, _, _ = scratch
    config = guarded_settings(database_url=url, langgraph_checkpoint_backend="postgres")
    request = make_request(scratch)
    checkpoint = {"configurable": {"thread_id": request.run_id}}
    sends = []

    def handler(http_request):
        sends.append(http_request.method)
        if failure == "timeout":
            raise httpx.ReadTimeout("Synthetic response loss", request=http_request)
        return response(http_request, missing=failure == "missing")

    def unavailable(*_args, **_kwargs):
        raise BudgetUnavailable("Synthetic settlement database loss.")

    with monkeypatch.context() as patch:
        if failure == "restart":
            patch.setattr(BudgetReservations, "complete_dispatch", unavailable)
        with open_agent_runtime(
            config, session_factory=sessions, fixture_transport=httpx.MockTransport(handler)
        ) as runtime:
            with pytest.raises((APITimeoutError, BudgetDenied, BudgetUnavailable)):
                runtime.graph.invoke(
                    create_initial_state("Synthetic case", run_id=request.run_id), config=checkpoint
                )
    with open_agent_runtime(
        config, session_factory=sessions, fixture_transport=httpx.MockTransport(handler)
    ) as restarted:
        with pytest.raises(APIConnectionError):
            restarted.graph.invoke(None, config=checkpoint)
    assert sends == ["POST"]
    [attempt] = ledger_rows(sessions, request.run_id)
    assert attempt.estimated_cost_usd is None
    expected = "dispatch_authorized" if failure == "restart" else "unresolved"
    with sessions() as db:
        reservation = db.get(InferenceBudgetReservation, (request.run_id, attempt.task_id))
        assert reservation.state == expected and reservation.charge_usd is None
        assert db.get(InferenceBudgetState, 1).outstanding_usd >= Decimal("0.09")
    with pytest.raises(BudgetDenied):
        BudgetReservations(sessions, SYNTHETIC_POLICY, config).complete_dispatch(
            request.run_id,
            attempt.task_id,
            [],
            returned=True,
            price=config.llm_price_profiles[0],
        )


def test_concurrent_budget_denial_never_reaches_transport(guarded_scratch):
    scratch, url = guarded_scratch
    sessions, _, today = scratch
    config = guarded_settings(database_url=url, langgraph_checkpoint_backend="postgres")
    budget = BudgetReservations(sessions, SYNTHETIC_POLICY, config)
    with sessions() as db:
        state = db.get(InferenceBudgetState, 1)
        day = db.get(InferenceBudgetDay, (1, today))
        to_hold = (
            SYNTHETIC_POLICY.daily_usd - state.outstanding_usd - day.settled_usd - Decimal("0.10")
        )
    while to_hold > 0:
        token = min(to_hold, Decimal("0.25"))
        budget.reserve(make_request(scratch, str(token)), "investigation")
        to_hold -= token
    began, release = Event(), Event()
    calls = []
    first, second = make_request(scratch), make_request(scratch)

    def send(request):
        calls.append(request.method)
        began.set()
        assert release.wait(10)
        return response(request)

    def dispatch(run_id):
        with open_agent_runtime(
            config, session_factory=sessions, fixture_transport=httpx.MockTransport(send)
        ) as runtime:
            return runtime.graph.invoke(
                create_initial_state("Synthetic case", run_id=run_id),
                config={"configurable": {"thread_id": run_id}},
            )

    with ThreadPoolExecutor(max_workers=2) as threads:
        first_future = threads.submit(dispatch, first.run_id)
        try:
            assert began.wait(10)
            denied = threads.submit(dispatch, second.run_id)
            with pytest.raises(APIConnectionError):
                denied.result(timeout=8)
        finally:
            release.set()
        with pytest.raises(APIConnectionError):
            first_future.result(timeout=10)
    assert calls == ["POST"]
    assert not ledger_rows(sessions, second.run_id)


def test_invalid_tariff_records_safe_workflow_failure_without_approval(guarded_scratch):
    scratch, url = guarded_scratch
    sessions, owner, _ = scratch
    config = guarded_settings(
        database_url=url, langgraph_checkpoint_backend="postgres", llm_price_profiles=[]
    )
    fixture = Mock()
    run_id = str(uuid4())
    with open_agent_runtime(
        config, session_factory=sessions, fixture_transport=httpx.MockTransport(fixture)
    ) as runtime:
        with sessions() as db, pytest.raises(AgentWorkflowExecutionError):
            start_agent_investigation(
                db,
                runtime.graph,
                AgentInvestigationStartRequest(user_query="Synthetic case"),
                owner_id=owner,
                checkpoint_backend="postgres",
                usage_accounting_version=COUNTER_VERSION,
                run_id_factory=lambda: run_id,
            )
    fixture.assert_not_called()
    assert not ledger_rows(sessions, run_id)
    with sessions() as db:
        assert db.get(AgentRun, run_id).status == "failed"


def test_provider_reported_model_mismatch_holds_exposure_and_pauses_admission(
    guarded_scratch, monkeypatch
):
    scratch, url = guarded_scratch
    sessions, _, today = scratch
    config = guarded_settings(database_url=url, langgraph_checkpoint_backend="postgres")
    later = datetime.now(UTC) + timedelta(days=1)
    # Move only the budget clock forward and keep the fixture run deadline valid.
    request = make_request(scratch)
    with sessions.begin() as db:
        db.get(AgentRun, request.run_id).started_at = later
        assert db.get(InferenceBudgetDay, (1, today)) is not None
    monkeypatch.setattr(inference_budget, "_database_now", lambda _: later)
    fixture = Mock(side_effect=lambda request: response(request, model="different-synthetic-model"))
    with open_agent_runtime(
        config, session_factory=sessions, fixture_transport=httpx.MockTransport(fixture)
    ) as runtime:
        with pytest.raises(BudgetDenied, match="could not be safely accounted"):
            runtime.graph.invoke(
                create_initial_state("Synthetic case", run_id=request.run_id),
                config={"configurable": {"thread_id": request.run_id}},
            )
    fixture.assert_called_once()
    [attempt] = ledger_rows(sessions, request.run_id)
    assert attempt.cost_status == "unpriced" and attempt.estimated_cost_usd is None
    with sessions() as db:
        assert db.get(InferenceBudgetState, 1).paused_at is not None
        reservation = db.get(InferenceBudgetReservation, (request.run_id, attempt.task_id))
        assert reservation.state == "unresolved" and reservation.reserved_usd == Decimal("0.09")


def test_committed_approval_recovers_even_when_inference_cannot_run(guarded_scratch, monkeypatch):
    scratch, url = guarded_scratch
    sessions, _, _ = scratch
    request = make_request(scratch)
    run_id = request.run_id
    suffix = run_id[:8].upper()
    asset_code, actor = f"M5{suffix}-001", str(uuid4())
    with sessions.begin() as db:
        db.get(InferenceBudgetState, 1).paused_at = datetime.now(UTC)
        db.add(
            Principal(id=actor, issuer="synthetic", subject=actor, role="supervisor", active=True)
        )
        db.add(
            Asset(
                asset_code=asset_code,
                name="Synthetic guarded pump",
                asset_type="pump",
                status="operational",
                criticality="low",
                location="Synthetic test",
            )
        )
    with sessions() as db:
        proposal = propose_work_order(
            db,
            approval_fixture_request(asset_code, run_id),
            work_order_number_factory=lambda: f"WO-M5-{suffix}",
        )
    graph = approval_fixture_graph(url)
    state = create_initial_state("Synthetic approval", run_id=run_id)
    state["status"] = AgentStatus.WAITING_FOR_APPROVAL
    state["work_order_proposal"] = proposal
    state["approval_interrupt"] = WorkOrderApprovalInterrupt(
        run_id=run_id, thread_id=run_id, proposal=proposal
    )
    assert graph.invoke(state, config=durable_approvals._config(run_id))["__interrupt__"]
    with sessions() as db:
        queued = durable_approvals.queue_approval(
            db,
            lambda: graph,
            run_id,
            AgentApprovalDecisionRequest(
                decided_by=actor,
                decision="approved",
                request_version=1,
                decision_reason="Synthetic approval",
            ),
        )
        assert queued.approval_sync == "pending"
    factory = Mock(side_effect=AssertionError("The approval must not initialize the SDK"))
    monkeypatch.setattr("app.agent.runtime.create_chat_model", factory)
    monkeypatch.setenv("LLM_BUDGET_POLICY", "{invalid fixture budget")
    monkeypatch.setenv("LLM_PRICE_PROFILES", "{invalid fixture prices")
    config = Settings(
        _env_file=None, app_env="test", database_url=url, langgraph_checkpoint_backend="postgres"
    )
    with open_agent_runtime(config, session_factory=sessions) as restarted:
        durable_approvals.reconcile_one(sessions, restarted.graph, run_id)
    factory.assert_not_called()
    assert not ledger_rows(sessions, run_id)
    with sessions() as db:
        assert db.get(ApprovalResumeJob, run_id).state == "completed"
        assert db.get(AgentRun, run_id).status == "completed"
