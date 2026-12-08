from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import ANY, Mock

import pytest
from langchain_core.runnables import RunnableLambda

from app.agent.runtime import open_agent_runtime
from app.core.config import Settings
from app.llm.exceptions import LLMConfigurationError
from app.llm.provider import create_chat_model
from app.services.guarded_inference import GuardedInference
from app.services.inference_budget import BudgetUnavailable


@pytest.fixture
def runtime_dependencies(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    settings = Settings(
        _env_file=None,
        app_env="test",
        database_url=f"sqlite:///{(tmp_path / 'runtime.sqlite').as_posix()}",
        langgraph_checkpoint_path=str(tmp_path / "runtime_checkpoints.sqlite"),
        engineering_docs_collection="runtime_engineering_docs",
        embedding_model_name="fake-embedding-model",
    )
    engine = Mock()
    vector_client = Mock()
    embedding_provider = Mock()
    raw_model = Mock()
    investigation_model = Mock()
    diagnosis_model = Mock()
    tools = [Mock(), Mock(), Mock(), Mock()]
    proposal_node = Mock()
    checkpointer = Mock()
    graph = Mock()
    checkpoint_state = {"closed": False}

    factories = {
        "create_engine": Mock(return_value=engine),
        "SQLVectorStore": Mock(return_value=vector_client),
        "SentenceTransformerEmbeddingProvider": Mock(return_value=embedding_provider),
        "build_investigation_tools": Mock(return_value=tools),
        "create_chat_model": Mock(return_value=raw_model),
        "bind_investigation_tools": Mock(
            return_value=RunnableLambda(lambda messages: investigation_model(messages))
        ),
        "bind_diagnosis_output": Mock(
            return_value=RunnableLambda(lambda messages: diagnosis_model(messages))
        ),
        "create_propose_work_order_node": Mock(return_value=proposal_node),
        "build_agent_graph": Mock(return_value=graph),
    }

    for name, factory in factories.items():
        monkeypatch.setattr(f"app.agent.runtime.{name}", factory)

    @contextmanager
    def fake_open_checkpointer(checkpoint_path: str) -> Iterator[Mock]:
        assert checkpoint_path == settings.langgraph_checkpoint_path
        try:
            yield checkpointer
        finally:
            checkpoint_state["closed"] = True

    monkeypatch.setattr(
        "app.agent.runtime.open_sqlite_checkpointer",
        fake_open_checkpointer,
    )

    return {
        "settings": settings,
        "engine": engine,
        "vector_client": vector_client,
        "embedding_provider": embedding_provider,
        "raw_model": raw_model,
        "investigation_model": investigation_model,
        "diagnosis_model": diagnosis_model,
        "tools": tools,
        "proposal_node": proposal_node,
        "checkpointer": checkpointer,
        "graph": graph,
        "checkpoint_state": checkpoint_state,
        "factories": factories,
    }


def test_open_agent_runtime_composes_shared_dependencies(runtime_dependencies, monkeypatch) -> None:
    dependencies = runtime_dependencies
    settings = dependencies["settings"]
    factories = dependencies["factories"]
    session_factory = Mock()
    approval = (object(), object())
    monkeypatch.setattr(GuardedInference, "approved", lambda _: approval)

    with open_agent_runtime(
        settings,
        session_factory=session_factory,
    ) as runtime:
        assert runtime.graph is dependencies["graph"]
        assert dependencies["checkpoint_state"]["closed"] is False
        dependencies["engine"].dispose.assert_not_called()
        factories["create_chat_model"].assert_not_called()

        graph_args = factories["build_agent_graph"].call_args
        graph_args.args[0].invoke(["investigation prompt"])
        graph_args.kwargs["diagnosis_model"].invoke(["diagnosis prompt"])
        dependencies["investigation_model"].assert_called_once_with(["investigation prompt"])
        dependencies["diagnosis_model"].assert_called_once_with(["diagnosis prompt"])

    assert dependencies["checkpoint_state"]["closed"] is True
    dependencies["engine"].dispose.assert_called_once_with()

    factories["create_engine"].assert_called_once_with(
        settings.database_url,
        pool_pre_ping=True,
    )
    factories["SQLVectorStore"].assert_called_once_with(dependencies["engine"])
    factories["SentenceTransformerEmbeddingProvider"].assert_called_once_with(
        "fake-embedding-model"
    )

    tool_dependencies = factories["build_investigation_tools"].call_args.args[0]
    assert tool_dependencies.session_factory is session_factory
    assert tool_dependencies.vector_client is dependencies["vector_client"]
    assert tool_dependencies.embedding_provider is dependencies["embedding_provider"]
    assert tool_dependencies.engineering_docs_collection == "runtime_engineering_docs"

    factories["create_chat_model"].assert_called_once_with(
        settings, http_client=ANY, guarded=approval
    )
    factories["bind_investigation_tools"].assert_called_once_with(
        dependencies["raw_model"],
        dependencies["tools"],
    )
    factories["bind_diagnosis_output"].assert_called_once_with(dependencies["raw_model"])
    factories["create_propose_work_order_node"].assert_called_once_with(session_factory)
    factories["build_agent_graph"].assert_called_once()
    assert graph_args.args[1] is dependencies["tools"]
    assert graph_args.kwargs["proposal_node"] is dependencies["proposal_node"]
    assert graph_args.kwargs["checkpointer"] is dependencies["checkpointer"]
    assert graph_args.kwargs["observability_session_factory"] is session_factory


def test_open_agent_runtime_closes_checkpoint_on_build_failure(
    runtime_dependencies,
) -> None:
    dependencies = runtime_dependencies
    dependencies["factories"]["build_agent_graph"].side_effect = RuntimeError(
        "Synthetic graph build failure."
    )

    with pytest.raises(RuntimeError, match="Synthetic graph build failure"):
        with open_agent_runtime(
            dependencies["settings"],
            session_factory=Mock(),
        ):
            pytest.fail("The runtime must not yield after build failure.")

    assert dependencies["checkpoint_state"]["closed"] is True
    dependencies["engine"].dispose.assert_called_once_with()


def test_missing_model_credentials_fail_only_when_inference_is_invoked(
    runtime_dependencies,
    monkeypatch,
) -> None:
    dependencies = runtime_dependencies
    factories = dependencies["factories"]
    factories["create_chat_model"].side_effect = create_chat_model
    settings = dependencies["settings"].model_copy(
        update={"llm_provider": "openai", "openai_api_key": None}
    )
    monkeypatch.setattr(
        GuardedInference,
        "approved",
        lambda _: (
            SimpleNamespace(output_token_cap=30, inference_deadline_seconds=60),
            SimpleNamespace(tier="default"),
        ),
    )

    with open_agent_runtime(settings, session_factory=Mock()) as runtime:
        assert runtime.graph is dependencies["graph"]
        factories["create_chat_model"].assert_not_called()
        inference = factories["build_agent_graph"].call_args.args[0]
        with pytest.raises(LLMConfigurationError, match="OPENAI_API_KEY is required"):
            inference.invoke(["investigation prompt"])
        factories["bind_investigation_tools"].assert_not_called()
        dependencies["engine"].dispose.assert_not_called()

    dependencies["engine"].dispose.assert_called_once_with()
    assert dependencies["checkpoint_state"]["closed"] is True


def test_unapproved_runtime_leaves_model_client_uninitialized(runtime_dependencies) -> None:
    factories = runtime_dependencies["factories"]
    with open_agent_runtime(runtime_dependencies["settings"], session_factory=Mock()):
        inference = factories["build_agent_graph"].call_args.args[0]
        with pytest.raises(BudgetUnavailable, match="Explicit guarded inference approval"):
            inference.invoke(["synthetic"])
    factories["create_chat_model"].assert_not_called()
