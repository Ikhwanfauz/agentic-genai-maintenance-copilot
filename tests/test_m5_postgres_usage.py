import os
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from threading import Barrier
from uuid import uuid4

import httpx
import psycopg
import pytest
from langchain_core.runnables import RunnableLambda
from langgraph.graph import END, START, StateGraph
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from app.agent.postgres_checkpoint import PostgresAgentGraph, checkpoint_saver, connect_checkpoint
from app.agent.state import AgentState, create_initial_state
from app.core.config import Settings
from app.db.session import create_database_engine
from app.llm.provider import create_chat_model
from app.llm.usage import ProviderUsage, capture_request, capture_response
from app.models.agent_log import AgentRun
from app.models.model_usage import ModelCallAttempt
from app.services.model_usage import create_model_invoker, settle_model_call, start_model_call

NOW = datetime(2026, 12, 8, tzinfo=UTC)


@pytest.fixture(scope="module")
def scratch():
    if os.environ.get("RUN_M5_USAGE_POSTGRES_TESTS") != "1":
        pytest.skip("Requires a fresh, identity-checked M5 scratch database.")
    url = make_url(os.environ["DATABASE_URL"])
    assert url.drivername == "postgresql+psycopg"
    assert (url.host, url.port, url.username, url.query) == (
        "127.0.0.1",
        15432,
        "maintenance_v2_test",
        {},
    )
    assert re.fullmatch(r"maintenance_copilot_v2_m5_[0-9a-f]{8}", url.database or "")
    dsn = url.set(drivername="postgresql").render_as_string(hide_password=False)
    with psycopg.connect(
        dsn, options="-c default_transaction_read_only=on", connect_timeout=3
    ) as db:
        actual = db.execute(
            "SELECT current_database(), current_user, current_setting('transaction_read_only'), "
            "system_identifier::text, oid::text, shobj_description(oid, 'pg_database') "
            "FROM pg_control_system() CROSS JOIN pg_database WHERE datname = current_database()"
        ).fetchone()
        assert actual == (
            url.database,
            url.username,
            "on",
            os.environ["M5_CLUSTER"],
            os.environ["M5_OID"],
            os.environ["M5_MARKER"],
        )
        assert db.execute("SELECT version_num FROM alembic_version").fetchall() == [
            ("b34d4e6cf271",)
        ]
    engine = create_database_engine(url.render_as_string(hide_password=False))
    yield sessionmaker(engine), url.render_as_string(hide_password=False)
    engine.dispose()


def make_run(sessions):
    run_id = str(uuid4())
    with sessions.begin() as db:
        db.add(
            AgentRun(
                id=run_id,
                thread_id=run_id,
                usage_accounting_version=1,
                user_query="Synthetic M5 run",
            )
        )
    return run_id


def test_concurrent_reservation_and_settlement_do_not_duplicate_or_lose_counts(scratch):
    sessions, _ = scratch
    run_id = make_run(sessions)
    first, second = str(uuid4()), str(uuid4())
    config = Settings(_env_file=None, llm_price_profiles=[])
    gate = Barrier(2, timeout=5)

    def start():
        with sessions.begin() as db:
            gate.wait()
            return start_model_call(db, run_id, first, "investigation", config, NOW)

    with ThreadPoolExecutor(max_workers=2) as executor:
        assert sorted(executor.map(lambda _: start(), range(2))) == [False, True]
    with sessions.begin() as db:
        assert start_model_call(db, run_id, second, "synthesis", config, NOW)

    gate = Barrier(3, timeout=5)
    observations = [ProviderUsage(input_tokens=11, output_tokens=4, total_tokens=15)]

    def settle(task_id):
        with sessions.begin() as db:
            gate.wait()
            return settle_model_call(
                db, run_id, task_id, observations, returned=True, settings=config, started_at=NOW
            )

    with ThreadPoolExecutor(max_workers=3) as executor:
        assert sorted(executor.map(settle, [first, first, second])) == [False, True, True]
    with sessions() as db:
        rows = db.scalars(select(ModelCallAttempt).where(ModelCallAttempt.run_id == run_id)).all()
        assert len(rows) == 2
        assert all(row.usage_status == "complete" and row.cost_status == "unpriced" for row in rows)
        run = db.get(AgentRun, run_id)
        assert (run.model_calls, run.prompt_tokens, run.completion_tokens, run.total_tokens) == (
            2,
            22,
            8,
            30,
        )


def test_postgres_checkpoint_reopen_keeps_settled_request_single_use(scratch):
    sessions, url = scratch
    run_id = make_run(sessions)
    with connect_checkpoint(url) as db:
        db.execute("CREATE SCHEMA IF NOT EXISTS langgraph_checkpoints")
        checkpoint_saver(db).setup()
    config = Settings(_env_file=None, llm_max_retries=0, openai_api_key=SecretStr("mock-only"))
    invocations = []

    def transport(request):
        invocations.append(request.method)
        return httpx.Response(
            200,
            json={
                "id": "synthetic-id",
                "model": "synthetic",
                "service_tier": "default",
                "object": "chat.completion",
                "created": 0,
                "choices": [
                    {
                        "index": 0,
                        "message": {"role": "assistant", "content": "Synthetic"},
                        "finish_reason": "stop",
                    }
                ],
                "usage": {"prompt_tokens": 5, "completion_tokens": 2, "total_tokens": 7},
            },
        )

    with httpx.Client(
        transport=httpx.MockTransport(transport),
        event_hooks={"request": [capture_request], "response": [capture_response]},
    ) as client:
        model = create_chat_model(config, http_client=client)
        invoker = create_model_invoker(sessions, config)

        def call_model(state):
            invoker(state["run_id"], "investigation", model, state["messages"])
            raise RuntimeError("Synthetic process exit after settlement")

        def open_graph():
            builder = StateGraph(AgentState)
            builder.add_node("call_model", RunnableLambda(call_model))
            builder.add_edge(START, "call_model")
            builder.add_edge("call_model", END)
            return PostgresAgentGraph(builder.compile(checkpointer=True), url)

        checkpoint = {"configurable": {"thread_id": run_id}}
        with pytest.raises(RuntimeError, match="Synthetic process exit"):
            open_graph().invoke(
                create_initial_state("Synthetic case", run_id=run_id), config=checkpoint
            )
        with pytest.raises(RuntimeError, match="already attempted"):
            open_graph().invoke(None, config=checkpoint)
    assert invocations == ["POST"]
    with sessions() as db:
        row = db.scalars(select(ModelCallAttempt).where(ModelCallAttempt.run_id == run_id)).one()
        assert (row.outcome, row.total_tokens, row.provider_attempts) == ("returned", 7, 1)
