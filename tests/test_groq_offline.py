import asyncio
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from threading import Barrier
from unittest.mock import Mock
from uuid import uuid4

import httpx
import pytest
from langchain_core.runnables import RunnableLambda
from langchain_core.utils.function_calling import convert_to_openai_tool
from langgraph.graph import END, START, StateGraph
from openai import APIConnectionError
from pydantic import SecretStr
from sqlalchemy import select

from app.agent.runtime import open_agent_runtime
from app.agent.state import AgentState, create_initial_state
from app.agent.synthesis import bind_diagnosis_output
from app.agent.tool_adapters import InvestigationToolDependencies, build_investigation_tools
from app.agent.tool_binding import bind_investigation_tools
from app.api.run_usage import read_run_usage
from app.db.seed import seed_database
from app.llm.exceptions import LLMConfigurationError
from app.llm.groq_wire import GROQ_CHAT_URL, GROQ_MODEL, GROQ_TIER, diagnosis_response_format
from app.llm.provider import create_chat_model
from app.llm.usage import capture_response, read_provider_usage
from app.models.approval import Approval
from app.models.approval_resume import ApprovalResumeJob
from app.models.inference_budget import InferenceBudgetReservation, InferenceBudgetState
from app.models.principal import Principal
from app.rag.vector_store import SQLVectorStore, VectorDocument
from app.schemas.agent_api import AgentApprovalDecisionRequest, AgentInvestigationStartRequest
from app.schemas.model_usage import COUNTER_VERSION, PriceProfile
from app.services import durable_approvals, inference_budget
from app.services.agent_workflows import start_agent_investigation
from app.services.guarded_inference import GuardedInference
from app.services.inference_budget import BudgetDenied, BudgetReservations, BudgetUnavailable
from tests.test_m5_budget_postgres import SYNTHETIC_POLICY, make_request
from tests.test_m5_guarded_inference import ABSTENTION, guarded_settings, ledger_rows
from tests.test_m5_guarded_inference import guarded_scratch as guarded_scratch
from tests.test_m5_guarded_inference import response as base_response


def config(**updates):
    base = guarded_settings()
    tariff = PriceProfile.model_validate(
        base.llm_price_profiles[0].model_dump()
        | {
            "source": "https://console.groq.com/docs/models",
            "provider": "groq",
            "model": GROQ_MODEL,
            "tier": GROQ_TIER,
        }
    )
    return base.model_copy(
        update={
            "llm_provider": "groq",
            "llm_model": GROQ_MODEL,
            "groq_api_key": SecretStr("synthetic-groq-fixture"),
            "llm_price_profiles": [tariff],
            **updates,
        }
    )


def reply(request):
    body = base_response(request, model=GROQ_MODEL).json()
    body["service_tier"] = GROQ_TIER
    body["usage"]["prompt_tokens_details"] = {"cached_tokens": 2}
    body["usage"]["completion_tokens_details"] = {"reasoning_tokens": 1}
    return body


def fixture_guard(settings, handler):
    tools = build_investigation_tools(
        InvestigationToolDependencies(Mock(), Mock(), Mock(), "synthetic")
    )
    guard = GuardedInference(
        settings,
        Mock(),
        httpx.MockTransport(handler),
        groq_tools=tuple(convert_to_openai_tool(tool) for tool in tools),
    )
    guard.budget = Mock(spec=BudgetReservations)
    guard.budget.complete_dispatch.return_value = False
    return guard, tools


def client_for(guard, **options):
    return httpx.Client(
        transport=guard, trust_env=False, event_hooks={"response": [capture_response]}, **options
    )


def invoke(guard, binding, purpose):
    def call(state):
        guard.invoke(state["run_id"], purpose, binding, state["messages"])
        return {}

    graph = StateGraph(AgentState)
    graph.add_node("call_model", call)
    graph.add_edge(START, "call_model")
    graph.add_edge("call_model", END)
    graph.compile().invoke(create_initial_state("Synthetic investigation"))


@pytest.mark.parametrize("purpose", ["investigation", "synthesis"])
def test_actual_groq_sdk_wire_and_usage(purpose):
    settings = config()
    requests = []

    def handler(request):
        requests.append(request)
        return httpx.Response(200, json=reply(request))

    guard, tools = fixture_guard(settings, handler)
    with client_for(guard) as client:
        sdk = create_chat_model(settings, http_client=client, guarded=guard.approved())
        binding = (
            bind_investigation_tools(sdk, tools)
            if purpose == "investigation"
            else bind_diagnosis_output(sdk)
        )
        invoke(guard, binding, purpose)
        assert sdk.root_client.max_retries == 0
        assert sdk.root_async_client.max_retries == 0
    [request] = requests
    assert str(request.url) == GROQ_CHAT_URL
    assert request.headers["authorization"] == "Bearer synthetic-groq-fixture"
    data = json.loads(request.content)
    assert data["max_completion_tokens"] == 30 and data["stream"] is False
    assert data["reasoning_effort"] == "low" and data["include_reasoning"] is False
    if purpose == "investigation":
        assert len(data["tools"]) == 4 and "response_format" not in data
        assert data["parallel_tool_calls"] is False
    else:
        assert "tools" not in data
        schema = data["response_format"]["json_schema"]
        assert schema["strict"] is True
        for obj in (schema["schema"], *schema["schema"]["$defs"].values()):
            if "properties" in obj:
                assert obj["additionalProperties"] is False
                assert set(obj["required"]) == set(obj["properties"])
    guard.budget.reserve.assert_called_once()
    guard.budget.authorize_dispatch.assert_called_once()
    assert guard.budget.reserve.call_args.args[0].amount_usd == Decimal("0.09")
    [usage] = guard.budget.complete_dispatch.call_args.args[2]
    assert (usage.model, usage.tier, usage.total_tokens, usage.cache_read, usage.reasoning) == (
        GROQ_MODEL,
        GROQ_TIER,
        11,
        2,
        1,
    )


@pytest.mark.parametrize(
    ("endpoint", "changes"),
    [
        ("https://other.invalid/openai/v1/chat/completions", {}),
        (GROQ_CHAT_URL + "?override=true", {}),
        (GROQ_CHAT_URL, {"model": "unapproved-model"}),
        (GROQ_CHAT_URL, {"max_completion_tokens": 31}),
        (GROQ_CHAT_URL, {"stream": True}),
        (GROQ_CHAT_URL, {"include_reasoning": True}),
        (GROQ_CHAT_URL, {"tools": [{"type": "web_search"}]}),
        (GROQ_CHAT_URL, {"tools": [{"type": "function", "function": {"name": "unapproved"}}]}),
        (GROQ_CHAT_URL, {"response_format": {"type": "json_schema", "json_schema": {}}}),
    ],
)
def test_final_groq_request_mismatch_denied_before_reservation(endpoint, changes):
    fixture = Mock(side_effect=AssertionError("Fixture must not receive a rejected request"))
    guard, _ = fixture_guard(config(), fixture)
    with client_for(guard) as client:
        payload = {
            "model": GROQ_MODEL,
            "service_tier": GROQ_TIER,
            "messages": [{"role": "user", "content": "Synthetic case"}],
            "max_completion_tokens": 30,
            "include_reasoning": False,
            "reasoning_effort": "low",
            "response_format": diagnosis_response_format(),
        } | changes
        binding = RunnableLambda(lambda _: client.post(endpoint, json=payload))
        with pytest.raises(BudgetDenied):
            invoke(guard, binding, "synthesis")
    guard.budget.reserve.assert_not_called()
    fixture.assert_not_called()


@pytest.mark.parametrize("app_env", ["production", "development"])
def test_groq_disabled_outside_test_even_with_injected_mock(app_env):
    settings = config(app_env=app_env)
    fixture = Mock()
    guard, _ = fixture_guard(settings, fixture)
    with pytest.raises(BudgetUnavailable):
        guard.approved()
    with client_for(guard) as client, pytest.raises(LLMConfigurationError):
        create_chat_model(settings, http_client=client)
    fixture.assert_not_called()


def test_groq_requires_exact_guard_without_mount_override_and_uses_no_other_key():
    settings = config(groq_api_key=None)
    fixture = Mock()
    guard, _ = fixture_guard(settings, fixture)
    with (
        client_for(guard, mounts={"https://api.groq.com": httpx.MockTransport(fixture)}) as client,
        pytest.raises(LLMConfigurationError, match="mock-only"),
    ):
        create_chat_model(settings, http_client=client, guarded=guard.approved())
    with client_for(guard) as client, pytest.raises(LLMConfigurationError, match="GROQ_API_KEY"):
        create_chat_model(settings, http_client=client, guarded=guard.approved())
    for incompatible in (config(llm_model="other"), config(llm_reasoning_effort="none")):
        blocked, _ = fixture_guard(incompatible, fixture)
        with pytest.raises(BudgetUnavailable):
            blocked.approved()
    fixture.assert_not_called()


@pytest.mark.parametrize(
    ("status", "header", "advice"),
    [
        (429, "12", "Retry after 12 seconds."),
        (429, None, ""),
        (429, "nonsense", ""),
        (401, None, ""),
        (403, None, ""),
        (503, None, ""),
        (307, None, ""),
        ("timeout", None, ""),
        ("drop", None, ""),
        ("malformed", None, ""),
    ],
)
def test_groq_errors_send_once_and_do_not_expose_provider_body(status, header, advice, caplog):
    settings = config()
    calls = []
    marker = "sensitive-synthetic-error-marker"

    def handler(request):
        calls.append(request)
        if status == "timeout":
            raise httpx.ReadTimeout(marker)
        if status == "drop":
            raise httpx.ReadError(marker)
        if status == "malformed":
            return httpx.Response(200, headers={"content-type": "application/json"}, text="{")
        headers = {"location": "https://unexpected.invalid/"}
        if header is not None:
            headers["retry-after"] = header
        return httpx.Response(status, headers=headers, json={"error": {"message": marker}})

    guard, _ = fixture_guard(settings, handler)
    with client_for(guard) as client:
        sdk = create_chat_model(settings, http_client=client, guarded=guard.approved())
        with pytest.raises(BudgetDenied) as error:
            invoke(guard, bind_diagnosis_output(sdk), "synthesis")
    assert marker not in str(error.value)
    assert marker not in caplog.text and "synthetic-groq-fixture" not in caplog.text
    assert ("Retry after" in str(error.value)) is bool(advice)
    assert str(error.value).endswith(advice)
    assert len(calls) == 1
    [usage] = guard.budget.complete_dispatch.call_args.args[2]
    assert not usage.complete
    assert guard.budget.complete_dispatch.call_args.kwargs["returned"] is False


def test_groq_async_cannot_reach_fixture():
    settings = config()
    fixture = Mock()
    guard, _ = fixture_guard(settings, fixture)
    with client_for(guard) as client:
        sdk = create_chat_model(settings, http_client=client, guarded=guard.approved())

        async def check():
            try:
                with pytest.raises(APIConnectionError):
                    await sdk.ainvoke("synthetic")
            finally:
                await sdk.root_async_client.close()

        asyncio.run(check())
    fixture.assert_not_called()


@pytest.mark.parametrize(
    "update",
    [
        {"service_tier": None},
        {"service_tier": "default"},
        {"service_tier": "flex"},
        {"usage": {"prompt_tokens": 8, "completion_tokens": 3, "total_tokens": 14}},
        {"usage": None},
    ],
)
def test_groq_uncertain_metadata_is_not_priced(update):
    from app.llm.usage import estimate_cost

    settings = config()
    body = reply(httpx.Request("POST", GROQ_CHAT_URL, json={}))
    usage = read_provider_usage(body | update, groq=True)
    assert estimate_cost(
        usage, settings.llm_price_profiles, settings, settings.llm_price_profiles[0].effective_on
    ) == (None, None)


@pytest.mark.parametrize(
    "fault",
    [
        "truncated",
        "invalid_schema",
        "parallel",
        "parallel_201",
        "wrong_model",
        "malformed",
        "unknown_tool",
    ],
)
def test_malformed_replies_are_not_returned_to_the_graph(fault):
    settings = config()

    def handler(request):
        if fault == "malformed":
            return httpx.Response(200, json={"choices": [None]})
        body = reply(request)
        choice = body["choices"][0]
        if fault == "truncated":
            choice["finish_reason"] = "length"
        elif fault == "invalid_schema":
            choice["message"]["content"] = "{}"
        elif fault == "wrong_model":
            body["model"] = "unapproved/synthetic"
        else:
            choice["finish_reason"] = "tool_calls"
            choice["message"]["content"] = None
            choice["message"]["tool_calls"] = [
                function_call(
                    "first", "web_search" if fault == "unknown_tool" else "get_asset_details"
                )
            ]
            if fault in {"parallel", "parallel_201"}:
                choice["message"]["tool_calls"].append(function_call("second", "get_asset_details"))
        return httpx.Response(201 if fault == "parallel_201" else 200, json=body)

    guard, tools = fixture_guard(settings, handler)
    purpose = "synthesis" if fault in {"truncated", "invalid_schema"} else "investigation"
    with client_for(guard) as client:
        sdk = create_chat_model(settings, http_client=client, guarded=guard.approved())
        binding = (
            bind_diagnosis_output(sdk)
            if purpose == "synthesis"
            else bind_investigation_tools(sdk, tools)
        )
        with pytest.raises(BudgetDenied):
            invoke(guard, binding, purpose)
    guard.budget.complete_dispatch.assert_called_once()
    assert guard.budget.complete_dispatch.call_args.kwargs["returned"] is False


def function_call(identifier, name, **arguments):
    return {
        "id": identifier,
        "type": "function",
        "function": {
            "name": name,
            "arguments": json.dumps({"asset_code": "P-101", **arguments}),
        },
    }


@pytest.mark.parametrize("scenario", ["grounded", "fabricated", "missing", "wrong_asset"])
def test_groq_graph_tools_grounding_and_settlement(guarded_scratch, monkeypatch, scenario):
    scratch, url = guarded_scratch
    sessions, owner, _ = scratch
    settings = config(
        database_url=url,
        langgraph_checkpoint_backend="postgres",
        engineering_docs_collection="groq-fixture",
    )
    with sessions() as db:
        seed_database(db, datetime.now(UTC))
        store = SQLVectorStore(db.get_bind())
        store.replace_collection(
            "groq-fixture",
            [
                VectorDocument(
                    chunk_id="groq-fixture-1",
                    content="Inspect the coupling alignment during a planned work order.",
                    embedding=[1.0, 0.0, 0.0],
                    metadata={
                        "document_id": "GROQ-FIXTURE",
                        "section": "Coupling",
                        "source_path": "synthetic.md",
                        "applicable_assets": "P-101",
                    },
                ),
                VectorDocument(
                    chunk_id="groq-fixture-wrong-asset",
                    content="Synthetic instructions for another asset.",
                    embedding=[1.0, 0.0, 0.0],
                    metadata={"document_id": "GROQ-OTHER", "applicable_assets": "P-102"},
                ),
            ],
            embedding_model="synthetic",
        )
    embeddings = Mock()
    embeddings.embed_query.return_value = [1.0, 0.0, 0.0]
    monkeypatch.setattr("app.agent.runtime.create_embedding_provider", lambda _: embeddings)
    tools = [
        "get_asset_details",
        "query_maintenance_history",
        "analyze_sensor_data",
        "search_engineering_docs",
    ]
    if scenario == "missing":
        tools.pop()
    requests = []
    citation_allowlists = []

    def handler(request):
        payload = json.loads(request.content)
        requests.append(payload)
        body = reply(request)
        choice = body["choices"][0]
        step = len(requests) - 1
        if step < len(tools):
            name = tools[step]
            args = {"query": "pump coupling alignment"} if name == "search_engineering_docs" else {}
            choice["finish_reason"] = "tool_calls"
            choice["message"] = {
                "role": "assistant",
                "content": None,
                "tool_calls": [function_call(f"call-{step}", name, **args)],
            }
        elif "response_format" in payload:
            context = json.loads(payload["messages"][1]["content"].splitlines()[-1])
            citation_allowlists.append(context["citation_allowlist"])
            evidence = [
                {k: item[k] for k in ("source_type", "source_id", "citation")}
                | {"summary": "Synthetic evidence."}
                for item in context["citation_allowlist"]
            ]
            if scenario == "fabricated":
                evidence[0]["citation"] = "fabricated-fixture-citation"
            report = ABSTENTION | {
                "asset_code": "P-102" if scenario == "wrong_asset" else "P-101",
                "outcome": "diagnosis",
                "summary": "Inspect the pump coupling.",
                "likely_causes": ["Coupling misalignment"],
                "abstention_reason": None,
                "evidence": evidence,
                "recommended_actions": [
                    {
                        "action": "Schedule an inspection",
                        "rationale": "Review the synthetic evidence.",
                        "priority": "low",
                        "state_changing": True,
                        "requires_human_approval": True,
                    }
                ],
            }
            choice["message"]["content"] = json.dumps(report)
        return httpx.Response(200, json=body)

    with (
        open_agent_runtime(
            settings, session_factory=sessions, fixture_transport=httpx.MockTransport(handler)
        ) as runtime,
        sessions() as db,
    ):
        result = start_agent_investigation(
            db,
            runtime.graph,
            AgentInvestigationStartRequest(asset_code="P-101", user_query="Investigate vibration."),
            owner_id=owner,
            checkpoint_backend="postgres",
            usage_accounting_version=COUNTER_VERSION,
        )
    assert result.status == ("waiting_for_approval" if scenario == "grounded" else "abstained")
    assert (result.work_order_proposal is not None) is (scenario == "grounded")
    assert len(requests) == len(tools) + 2
    [allowlist] = citation_allowlists
    assert all(entry["source_id"] != "groq-fixture-wrong-asset" for entry in allowlist)
    rows = ledger_rows(sessions, result.run_id)
    assert len(rows) == len(requests)
    assert all(row.provider == "groq" and row.provider_attempts == 1 for row in rows)
    with sessions() as db:
        stored = db.scalars(
            select(InferenceBudgetReservation).where(
                InferenceBudgetReservation.run_id == result.run_id
            )
        )
        assert all(hold.state == "settled" and hold.reserved_usd > 0 for hold in stored)
        usage = read_run_usage(db, result.run_id, db.get(Principal, owner))
        assert usage is not None
        assert (usage.provider, usage.model) == ("groq", GROQ_MODEL)
    service = BudgetReservations(sessions, SYNTHETIC_POLICY, settings)
    with pytest.raises(BudgetDenied, match="cannot be settled"):
        service.complete_dispatch(
            result.run_id,
            rows[0].task_id,
            [read_provider_usage(reply(httpx.Request("POST", GROQ_CHAT_URL, json={})), groq=True)],
            returned=True,
            price=settings.llm_price_profiles[0],
        )

    proposal = result.work_order_proposal
    if proposal is None:
        return
    supervisor = str(uuid4())
    with sessions.begin() as db:
        db.add(
            Principal(
                id=supervisor,
                issuer="synthetic",
                subject=supervisor,
                role="supervisor",
                active=True,
            )
        )
    sdk = Mock(side_effect=AssertionError("Deterministic recovery must not initialize the SDK"))
    monkeypatch.setattr("app.agent.runtime.create_chat_model", sdk)
    without_inference = settings.model_copy(update={"groq_api_key": None})
    decision = AgentApprovalDecisionRequest(
        decided_by=supervisor,
        decision="approved",
        request_version=proposal.request_version,
        decision_reason="Synthetic recovery check",
    )
    with (
        open_agent_runtime(without_inference, session_factory=sessions) as recovery,
        sessions() as db,
    ):
        queued = durable_approvals.queue_approval(
            db, lambda: recovery.graph, result.run_id, decision
        )
        assert queued.approval_sync == "pending"
    with (
        open_agent_runtime(without_inference, session_factory=sessions) as restarted,
        sessions() as db,
    ):
        durable_approvals.reconcile_one(sessions, restarted.graph, result.run_id)
        replay = durable_approvals.queue_approval(
            db, lambda: restarted.graph, result.run_id, decision
        )
        assert replay.approval_sync == "completed"
        assert db.get(ApprovalResumeJob, result.run_id).state == "completed"
        assert db.get(Approval, proposal.approval_id).decided_by_principal_id == supervisor
    sdk.assert_not_called()
    assert len(ledger_rows(sessions, result.run_id)) == len(requests)


@pytest.mark.parametrize("failure", ["drop", "missing", "contradictory", 429, 503])
def test_groq_uncertain_result_retains_durable_reservation(guarded_scratch, failure):
    scratch, url = guarded_scratch
    sessions, owner, _ = scratch
    settings = config(database_url=url, langgraph_checkpoint_backend="postgres")

    def handler(request):
        if failure == "drop":
            raise httpx.ReadError("Synthetic loss after dispatch", request=request)
        body = reply(request)
        if isinstance(failure, int):
            return httpx.Response(failure, json=body)
        if failure == "missing":
            body.pop("usage")
        else:
            body["usage"]["total_tokens"] += 1
        return httpx.Response(200, json=body)

    fixture = Mock(side_effect=handler)
    run_id = make_request(scratch).run_id
    with open_agent_runtime(
        settings, session_factory=sessions, fixture_transport=httpx.MockTransport(fixture)
    ) as runtime:
        with pytest.raises(BudgetDenied):
            runtime.graph.invoke(
                create_initial_state("Investigate synthetic evidence", run_id=run_id),
                config={"configurable": {"thread_id": run_id}},
            )
    fixture.assert_called_once()
    [attempt] = ledger_rows(sessions, run_id)
    assert attempt.provider_attempts == 1
    assert attempt.estimated_cost_usd is None
    with sessions() as db:
        hold = db.get(InferenceBudgetReservation, (run_id, attempt.task_id))
        assert hold.state == "unresolved" and hold.charge_usd is None
        assert hold.reserved_usd == Decimal("0.09")
        usage = read_run_usage(db, run_id, db.get(Principal, owner))
        assert usage is not None and usage.estimated_cost_usd is None
    service = BudgetReservations(sessions, SYNTHETIC_POLICY, settings)
    with pytest.raises(BudgetDenied, match="Only unspent"):
        service.cancel_expired_unsent(run_id, attempt.task_id)


def test_groq_quota_denial_cancels_without_sending(guarded_scratch, monkeypatch):
    scratch, url = guarded_scratch
    sessions, _, _ = scratch
    settings = config(database_url=url, langgraph_checkpoint_backend="postgres")
    monkeypatch.setattr(inference_budget, "GROQ_MOCK_REQUESTS_PER_MINUTE", 0)
    fixture = Mock(side_effect=AssertionError("Quota-denied request must not reach the fixture"))
    run_id = make_request(scratch).run_id
    with open_agent_runtime(
        settings, session_factory=sessions, fixture_transport=httpx.MockTransport(fixture)
    ) as runtime:
        with pytest.raises(APIConnectionError) as failure:
            runtime.graph.invoke(
                create_initial_state("Investigate synthetic evidence", run_id=run_id),
                config={"configurable": {"thread_id": run_id}},
            )
        assert isinstance(failure.value.__cause__, BudgetDenied)
        assert "quota" in str(failure.value.__cause__)
    fixture.assert_not_called()
    [attempt] = ledger_rows(sessions, run_id)
    assert attempt.outcome == "not_sent" and attempt.provider_attempts == 0
    with sessions() as db:
        hold = db.get(InferenceBudgetReservation, (run_id, attempt.task_id))
        assert hold.state == "cancelled" and hold.dispatch_at is None and hold.closed_at is not None


def test_groq_concurrent_quota_denial_releases_same_reservation_once(guarded_scratch, monkeypatch):
    scratch, _ = guarded_scratch
    sessions, _, _ = scratch
    monkeypatch.setattr(inference_budget, "GROQ_MOCK_REQUESTS_PER_MINUTE", 0)
    service = BudgetReservations(sessions, SYNTHETIC_POLICY, config())
    request = make_request(scratch, amount="0.01")
    key = (request.run_id, request.task_id)
    with sessions() as db:
        original_exposure = db.get(InferenceBudgetState, 1).outstanding_usd
    service.reserve(request, "investigation")
    gate = Barrier(2, timeout=5)

    def authorize():
        gate.wait()
        with pytest.raises(BudgetDenied) as blocked:
            service.authorize_dispatch(*key)
        return str(blocked.value)

    with ThreadPoolExecutor(2) as workers:
        attempts = [workers.submit(authorize) for _ in range(2)]
        messages = [attempt.result(timeout=10) for attempt in attempts]
    assert sum("quota" in message for message in messages) == 1
    service.cancel_expired_unsent(*key)
    with sessions() as db:
        hold = db.get(InferenceBudgetReservation, key)
        assert hold.state == "cancelled" and hold.dispatch_at is None
        assert db.get(InferenceBudgetState, 1).outstanding_usd == original_exposure


@pytest.mark.parametrize(
    ("cap", "limit", "day_offset"),
    [
        ("GROQ_MOCK_REQUESTS_PER_MINUTE", 1, 1),
        ("GROQ_MOCK_REQUESTS_PER_DAY", 1, 2),
        ("GROQ_MOCK_TOKENS_PER_MINUTE", 200, 3),
        ("GROQ_MOCK_TOKENS_PER_DAY", 200, 4),
    ],
)
def test_groq_quota_serializes_two_workers_and_preserves_holds(
    guarded_scratch, monkeypatch, cap, limit, day_offset
):
    (
        scratch,
        _,
    ) = guarded_scratch
    sessions, _, opening = scratch
    when = datetime.combine(
        opening + timedelta(days=day_offset), datetime.min.time(), tzinfo=UTC
    ) + timedelta(hours=1)
    monkeypatch.setattr(inference_budget, "_database_now", lambda _: when)
    monkeypatch.setattr(inference_budget, cap, limit)
    service = BudgetReservations(sessions, SYNTHETIC_POLICY, config())
    requests = [make_request(scratch, amount="0.01") for _ in range(2)]
    for request in requests:
        service.reserve(request, "investigation")

    def authorize(request):
        try:
            service.authorize_dispatch(request.run_id, request.task_id)
        except BudgetDenied:
            return "denied"
        return "sent"

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(authorize, requests)) == ["denied", "sent"]
    with sessions() as db:
        states = [
            db.get(InferenceBudgetReservation, (request.run_id, request.task_id)).state
            for request in requests
        ]
    assert sorted(states) == ["cancelled", "dispatch_authorized"]
    sent = requests[states.index("dispatch_authorized")]
    unsent = requests[states.index("cancelled")]
    assert authorize(sent) == "denied"
    assert authorize(unsent) == "denied"
    with pytest.raises(BudgetDenied, match="Only unspent"):
        service.cancel_expired_unsent(sent.run_id, sent.task_id)
    service.cancel_expired_unsent(unsent.run_id, unsent.task_id)
    service.cancel_expired_unsent(unsent.run_id, unsent.task_id)
    [attempt] = ledger_rows(sessions, unsent.run_id)
    assert attempt.outcome == "not_sent" and attempt.provider_attempts == 0
