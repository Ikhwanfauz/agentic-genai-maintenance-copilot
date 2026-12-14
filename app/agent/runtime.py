from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from threading import Lock

import httpx
from langchain_core.runnables import Runnable, RunnableLambda
from langchain_core.utils.function_calling import convert_to_openai_tool
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.agent.checkpoint import open_sqlite_checkpointer
from app.agent.checkpoint_admin import active_legacy_runs
from app.agent.graph import build_agent_graph
from app.agent.postgres_checkpoint import PostgresAgentGraph, postgres_checkpoint_is_ready
from app.agent.proposal import create_propose_work_order_node
from app.agent.synthesis import bind_diagnosis_output
from app.agent.tool_adapters import (
    InvestigationToolDependencies,
    build_investigation_tools,
)
from app.agent.tool_binding import bind_investigation_tools
from app.core.config import Settings, get_settings
from app.db.session import SessionLocal, engine
from app.llm.usage import capture_response
from app.rag.embeddings import create_embedding_provider
from app.rag.vector_store import SQLVectorStore
from app.schemas.inference_budget import GuardedInferenceProfile
from app.schemas.model_usage import PriceProfile
from app.services.agent_workflows import AgentGraph

DatabaseSessionFactory = Callable[[], Session]


@dataclass(frozen=True)
class AgentRuntime:
    graph: AgentGraph


def create_chat_model(
    settings: Settings,
    *,
    http_client: httpx.Client,
    guarded: tuple[GuardedInferenceProfile, PriceProfile] | None,
):
    from app.llm.provider import create_chat_model as factory

    return factory(settings, http_client=http_client, guarded=guarded)


@contextmanager
def open_recruiter_runtime(settings: Settings) -> Iterator[AgentRuntime]:
    from app.evaluation.environment import EvaluationEmbeddingProvider
    from app.evaluation.fixture_registry import get_fixture_plan
    from app.evaluation.scripted_models import ScriptedDiagnosisModel, ScriptedInvestigationModel

    with SessionLocal() as database:
        if active_legacy_runs(database):
            raise RuntimeError("Unresolved legacy approvals block the recruiter runtime.")
    if not postgres_checkpoint_is_ready(settings.database_url):
        raise RuntimeError("PostgreSQL checkpoint schema is not ready.")

    fixture = get_fixture_plan("p101-proposal-awaiting-approval")
    tools = build_investigation_tools(
        InvestigationToolDependencies(
            session_factory=SessionLocal,
            vector_client=SQLVectorStore(engine),
            embedding_provider=EvaluationEmbeddingProvider(),
            engineering_docs_collection=settings.engineering_docs_collection,
        )
    )
    graph = build_agent_graph(
        ScriptedInvestigationModel(fixture),
        tools,
        diagnosis_model=ScriptedDiagnosisModel(fixture),
        proposal_node=create_propose_work_order_node(SessionLocal),
        checkpointer=True,
        observability_session_factory=SessionLocal,
    )
    yield AgentRuntime(graph=PostgresAgentGraph(graph, settings.database_url))


@contextmanager
def open_agent_runtime(
    settings: Settings | None = None,
    *,
    session_factory: DatabaseSessionFactory = SessionLocal,
    fixture_transport: httpx.MockTransport | None = None,
) -> Iterator[AgentRuntime]:
    from app.services.guarded_inference import GuardedInference

    resolved_settings = settings or get_settings()
    vector_engine = create_engine(
        resolved_settings.database_url,
        pool_pre_ping=True,
    )

    model_client: httpx.Client | None = None
    try:
        vector_client = SQLVectorStore(vector_engine)
        embedding_provider = create_embedding_provider(resolved_settings)
        tools = build_investigation_tools(
            InvestigationToolDependencies(
                session_factory=session_factory,
                vector_client=vector_client,
                embedding_provider=embedding_provider,
                engineering_docs_collection=resolved_settings.engineering_docs_collection,
            )
        )
        guard = GuardedInference(
            resolved_settings,
            session_factory,
            fixture_transport,
            groq_tools=(
                tuple(convert_to_openai_tool(tool) for tool in tools)
                if resolved_settings.llm_provider == "groq"
                else ()
            ),
        )

        model_lock = Lock()
        models: tuple[Runnable, Runnable] | None = None

        def inference_models() -> tuple[Runnable, Runnable]:
            nonlocal model_client, models
            with model_lock:
                if models is None:
                    approved = guard.approved()
                    client = httpx.Client(
                        transport=guard,
                        follow_redirects=False,
                        trust_env=False,
                        event_hooks={"response": [capture_response]},
                    )
                    try:
                        raw_model = create_chat_model(
                            resolved_settings, http_client=client, guarded=approved
                        )
                        models = (
                            bind_investigation_tools(raw_model, tools),
                            bind_diagnosis_output(raw_model),
                        )
                    except BaseException:
                        client.close()
                        raise
                    model_client = client
                return models

        proposal_node = create_propose_work_order_node(session_factory)

        def compile_graph(checkpointer=None):
            # RunnableLambda invokes the returned binding with the original input and config.
            # Checkpoint reads and approval nodes never call either inference runnable.
            return build_agent_graph(
                RunnableLambda(lambda _messages: inference_models()[0], name="investigation_model"),
                tools,
                diagnosis_model=RunnableLambda(
                    lambda _messages: inference_models()[1], name="diagnosis_model"
                ),
                proposal_node=proposal_node,
                checkpointer=checkpointer,
                observability_session_factory=session_factory,
                model_invoker=guard.invoke,
            )

        if resolved_settings.langgraph_checkpoint_backend == "postgres":
            with session_factory() as database:
                if active_legacy_runs(database):
                    raise RuntimeError("Unresolved legacy approvals block PostgreSQL cutover.")
            if not postgres_checkpoint_is_ready(resolved_settings.database_url):
                raise RuntimeError("PostgreSQL checkpoint schema is not ready.")
            # The wrapper binds a real saver for each read or locked write session.
            graph = compile_graph(checkpointer=True)
            yield AgentRuntime(graph=PostgresAgentGraph(graph, resolved_settings.database_url))
        else:
            with open_sqlite_checkpointer(
                resolved_settings.langgraph_checkpoint_path
            ) as checkpointer:
                yield AgentRuntime(graph=compile_graph(checkpointer))
    finally:
        try:
            if model_client is not None:
                model_client.close()
        finally:
            vector_engine.dispose()
