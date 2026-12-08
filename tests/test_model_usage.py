import json
from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import uuid4

import httpx
import pytest
from langchain_core.runnables import RunnableLambda
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.agent.graph import build_agent_graph
from app.agent.state import AgentState, create_initial_state
from app.agent.synthesis import bind_diagnosis_output
from app.core.config import Settings
from app.db.base import Base
from app.db.session import create_database_engine
from app.llm.provider import create_chat_model
from app.llm.usage import capture_request, capture_response, estimate_cost, read_provider_usage
from app.models.agent_log import AgentRun
from app.models.model_usage import ModelCallAttempt
from app.schemas.model_usage import COUNTER_VERSION, PriceProfile
from app.services.model_usage import create_model_invoker, settle_model_call, start_model_call

NOW = datetime(2026, 12, 8, tzinfo=UTC)
MODEL = "synthetic-accounting-snapshot"


@pytest.fixture
def database(tmp_path):
    engine = create_database_engine(f"sqlite:///{(tmp_path / 'usage.sqlite').as_posix()}")
    Base.metadata.create_all(engine)
    sessions = sessionmaker(engine)
    run_id = str(uuid4())
    with sessions.begin() as db:
        db.add(
            AgentRun(
                id=run_id,
                thread_id=run_id,
                user_query="Synthetic case",
                usage_accounting_version=COUNTER_VERSION,
            )
        )
    yield sessions, run_id
    engine.dispose()


def settings(**kwargs):
    return Settings(
        _env_file=None,
        app_env="test",
        llm_model=MODEL,
        llm_max_retries=1,
        openai_api_key=SecretStr("mock-transport-only"),
        **kwargs,
    )


def profile(**kwargs):
    return PriceProfile.model_validate(
        {
            "version": "synthetic-fixture",
            "effective_on": date(2000, 1, 1),
            "source": "https://developers.openai.com/api/docs/pricing",
            "provider": "openai",
            "model": MODEL,
            "tier": "default",
            "input_usd_per_million": "0.123456",
            "output_usd_per_million": "2.234567",
            **kwargs,
        }
    )


def provider_response(counts, *, content="Synthetic model response"):
    return httpx.Response(
        200,
        json={
            "id": "synthetic-id",
            "model": MODEL,
            "service_tier": "default",
            "object": "chat.completion",
            "created": 0,
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": content},
                    "finish_reason": "stop",
                }
            ],
            **({"usage": counts} if counts is not None else {}),
        },
    )


def test_exact_profile_cost_does_not_bill_reasoning_twice_or_assume_cache_metadata():
    usage = read_provider_usage(
        {
            "model": MODEL,
            "service_tier": "default",
            "usage": {
                "prompt_tokens": 11,
                "completion_tokens": 3,
                "total_tokens": 14,
                "prompt_tokens_details": {"cached_tokens": 2},
                "completion_tokens_details": {"reasoning_tokens": 2},
            },
        }
    )
    direct = profile(cache_read_usd_per_million="0.010001")
    expected = Decimal("0.000007834807")  # (9 × .123456 + 2 × .010001 + 3 × 2.234567) / 1M
    assert estimate_cost(usage, [direct], settings(), NOW.date()) == (expected, direct.version)
    assert estimate_cost(usage, [direct, direct], settings(), NOW.date()) == (None, None)
    assert estimate_cost(usage, [direct], settings(), date(1999, 1, 1)) == (None, None)
    azure = settings(
        llm_provider="azure_openai",
        azure_openai_deployment="synthetic-deployment",
        azure_openai_billing_region="synthetic-region",
        azure_openai_billing_sku="synthetic-paygo",
    )
    assert estimate_cost(usage, [direct], azure, NOW.date()) == (None, None)
    azure_price = profile(
        provider="azure_openai",
        deployment="synthetic-deployment",
        region="synthetic-region",
        sku="synthetic-paygo",
        source="https://azure.microsoft.com/en-us/pricing/details/azure-openai/",
        cache_read_usd_per_million="0.010001",
    )
    assert estimate_cost(usage, [azure_price], azure, NOW.date()) == (expected, azure_price.version)
    assert estimate_cost(
        usage,
        [azure_price],
        azure.model_copy(update={"azure_openai_billing_region": "other"}),
        NOW.date(),
    ) == (None, None)
    missing = read_provider_usage(
        {
            "model": MODEL,
            "service_tier": "default",
            "usage": {
                "input_tokens": 11,
                "output_tokens": 3,
                "total_tokens": 14,
            },
        }
    )
    assert estimate_cost(missing, [direct], settings(), NOW.date()) == (None, None)


@pytest.mark.parametrize(
    ("mode", "expected"), [("replacement", Decimal("0.000003")), ("surcharge", Decimal("0.000004"))]
)
def test_cache_write_billing_requires_explicit_rate_semantics(mode, expected):
    usage = read_provider_usage(
        {
            "model": MODEL,
            "service_tier": "default",
            "usage": {
                "input_tokens": 2,
                "output_tokens": 0,
                "total_tokens": 2,
                "input_tokens_details": {"cache_write_tokens": 1},
            },
        }
    )
    price = profile(
        input_usd_per_million="1", cache_write_usd_per_million="2", cache_write_mode=mode
    )
    assert estimate_cost(usage, [price], settings(), NOW.date()) == (expected, price.version)
    assert estimate_cost(usage, [profile()], settings(), NOW.date()) == (None, None)


def test_azure_adapter_keeps_the_actual_model_and_configured_deployment_separate(database):
    sessions, run_id = database
    config = settings(
        llm_provider="azure_openai",
        azure_openai_deployment="synthetic-deployment",
        azure_openai_endpoint="https://synthetic.example.invalid/",
        azure_openai_api_key=SecretStr("mock-only"),
    )

    def azure_transport(request):
        assert request.url.host == "synthetic.example.invalid"
        assert request.url.path == "/openai/v1/chat/completions"
        assert json.loads(request.content)["model"] == "synthetic-deployment"
        return provider_response({"prompt_tokens": 12, "completion_tokens": 3, "total_tokens": 15})

    with httpx.Client(
        transport=httpx.MockTransport(azure_transport),
        event_hooks={"request": [capture_request], "response": [capture_response]},
    ) as client:
        graph = build_agent_graph(
            create_chat_model(config, http_client=client),
            model_invoker=create_model_invoker(sessions, config),
        )
        graph.invoke(create_initial_state("Synthetic case", run_id=run_id))
    with sessions() as db:
        row = db.scalars(select(ModelCallAttempt)).one()
        assert (row.provider, row.deployment, row.cost_status) == (
            "azure_openai",
            "synthetic-deployment",
            "unpriced",
        )
        assert row.observations[0]["model"] == MODEL
        assert row.observations[0]["tier"] == "default"
        assert row.estimated_cost_usd is None


@pytest.mark.parametrize(
    ("usage", "expected", "cost_status"),
    [
        (None, ("unknown", None, None, None), "unknown"),
        ({"completion_tokens": 0}, ("partial", None, 0, None), "unknown"),
        (
            {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
            ("complete", 0, 0, 0),
            "unpriced",
        ),
        (
            {"prompt_tokens": True, "completion_tokens": 1, "total_tokens": 2},
            ("partial", None, 1, 2),
            "unknown",
        ),
        (
            {"prompt_tokens": 12, "completion_tokens": 1, "total_tokens": 999},
            ("partial", 12, 1, None),
            "unknown",
        ),
    ],
)
def test_sdk_retains_missing_fields_and_genuine_zero(database, usage, expected, cost_status):
    sessions, run_id = database
    config = settings()
    with httpx.Client(
        transport=httpx.MockTransport(lambda _: provider_response(usage)),
        event_hooks={"request": [capture_request], "response": [capture_response]},
    ) as client:
        model = create_chat_model(config, http_client=client)
        graph = build_agent_graph(model, model_invoker=create_model_invoker(sessions, config))
        graph.invoke(create_initial_state("Synthetic case", run_id=run_id))
    with sessions() as db:
        row = db.scalars(select(ModelCallAttempt)).one()
        assert (row.usage_status, row.input_tokens, row.output_tokens, row.total_tokens) == expected
        assert row.provider_attempts == 1 and row.cost_status == cost_status
        assert row.estimated_cost_usd is None


def test_real_adapter_counts_retry_and_synthesis_usage_before_parse_failure(database):
    sessions, run_id = database
    config = settings(llm_price_profiles=[profile()])
    calls = []

    def handle(request):
        calls.append(request.url.path)
        if len(calls) == 1:
            return httpx.Response(
                429,
                json={"error": {"message": "Synthetic rate limit"}},
                headers={"retry-after": "0.001"},
            )
        return provider_response(
            {"prompt_tokens": 12, "completion_tokens": 3, "total_tokens": 15},
            content="{}" if len(calls) == 3 else "Synthetic assessment",
        )

    with httpx.Client(
        transport=httpx.MockTransport(handle),
        event_hooks={"request": [capture_request], "response": [capture_response]},
    ) as client:
        model = create_chat_model(config, http_client=client)
        graph = build_agent_graph(
            model,
            diagnosis_model=bind_diagnosis_output(model),
            observability_session_factory=sessions,
            model_invoker=create_model_invoker(sessions, config),
        )
        with pytest.raises(ValueError):
            graph.invoke(create_initial_state("Synthetic case", run_id=run_id))
    assert len(calls) == 3
    with sessions() as db:
        rows = {row.purpose: row for row in db.scalars(select(ModelCallAttempt))}
        regular, synthesis = rows["investigation"], rows["synthesis"]
        assert (regular.provider_attempts, regular.usage_status, regular.estimated_cost_usd) == (
            2,
            "partial",
            None,
        )
        assert (synthesis.provider_attempts, synthesis.total_tokens, synthesis.outcome) == (
            1,
            15,
            "uncertain",
        )
        assert synthesis.estimated_cost_usd == Decimal("0.000008185173")
        run = db.get(AgentRun, run_id)
        assert (run.model_calls, run.prompt_tokens, run.completion_tokens, run.total_tokens) == (
            2,
            24,
            6,
            30,
        )
        assert (
            run.estimated_cost_usd == 0.0
        )  # Existing float is historical, the ledger owns precision.


def test_checkpoint_recovery_after_transport_timeout_does_not_redispatch(database):
    sessions, run_id = database
    invocations = []
    config = settings().model_copy(update={"llm_max_retries": 0})

    def timeout(request):
        invocations.append(request)
        raise httpx.ReadTimeout("Synthetic ambiguous network failure", request=request)

    with httpx.Client(
        transport=httpx.MockTransport(timeout),
        event_hooks={"request": [capture_request], "response": [capture_response]},
    ) as client:
        graph = build_agent_graph(
            create_chat_model(config, http_client=client),
            checkpointer=InMemorySaver(),
            model_invoker=create_model_invoker(sessions, config),
        )
        checkpoint = {"configurable": {"thread_id": run_id}}
        with pytest.raises(Exception, match="Request timed out"):
            graph.invoke(
                create_initial_state("Synthetic case", run_id=run_id), checkpoint, durability="sync"
            )
        with pytest.raises(RuntimeError, match="already attempted"):
            graph.invoke(None, checkpoint, durability="sync")
    assert len(invocations) == 1
    with sessions() as db:
        row = db.scalars(select(ModelCallAttempt)).one()
        assert (row.provider_attempts, row.outcome, row.usage_status, row.estimated_cost_usd) == (
            1,
            "uncertain",
            "unknown",
            None,
        )


def test_checkpoint_recovery_after_settlement_does_not_charge_again(database):
    sessions, run_id = database
    config = settings()
    invocations = []
    invoker = create_model_invoker(sessions, config)

    def successor(state):
        invoker(
            state["run_id"], "investigation", RunnableLambda(lambda _: invocations.append(True)), []
        )
        raise RuntimeError("Synthetic exit after settlement")

    builder = StateGraph(AgentState)
    builder.add_node("successor", successor)
    builder.add_edge(START, "successor")
    builder.add_edge("successor", END)
    graph = builder.compile(checkpointer=InMemorySaver())
    checkpoint = {"configurable": {"thread_id": run_id}}
    with pytest.raises(RuntimeError, match="Synthetic exit"):
        graph.invoke(
            create_initial_state("Synthetic case", run_id=run_id), checkpoint, durability="sync"
        )
    with pytest.raises(RuntimeError, match="already attempted"):
        graph.invoke(None, checkpoint, durability="sync")
    assert invocations == [True]
    with sessions() as db:
        row = db.scalars(select(ModelCallAttempt)).one()
        assert (row.provider_attempts, row.outcome, row.usage_status) == (0, "not_sent", "not_sent")


def test_repeat_settlement_and_started_row_do_not_inflate_totals(database):
    sessions, run_id = database
    config = settings(llm_price_profiles=[profile()])
    task_id = str(uuid4())
    observed = read_provider_usage(
        {
            "model": MODEL,
            "service_tier": "default",
            "usage": {
                "input_tokens": 0,
                "output_tokens": 0,
                "total_tokens": 0,
            },
        }
    )
    with sessions.begin() as db:
        assert start_model_call(db, run_id, task_id, "investigation", config, NOW)
    with sessions.begin() as db:
        assert not start_model_call(db, run_id, task_id, "investigation", config, NOW)
        row = db.get(ModelCallAttempt, (run_id, task_id))
        assert (row.outcome, row.provider_attempts, row.cost_status) == ("started", None, "unknown")
        assert settle_model_call(
            db, run_id, task_id, [observed], returned=True, settings=config, started_at=NOW
        )
    with sessions.begin() as db:
        assert not settle_model_call(
            db, run_id, task_id, [observed], returned=True, settings=config, started_at=NOW
        )
        assert db.get(AgentRun, run_id).model_calls == 1
        row = db.get(ModelCallAttempt, (run_id, task_id))
        assert row.cost_status == "estimated" and row.estimated_cost_usd == Decimal(0)
