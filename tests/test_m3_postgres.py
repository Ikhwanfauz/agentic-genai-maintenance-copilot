import os
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from threading import Barrier
from types import SimpleNamespace
from uuid import uuid4

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi import FastAPI
from fastapi.testclient import TestClient
from langgraph.graph import END, START, StateGraph
from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

import app.main as api_main
from app.agent.approval import await_work_order_approval
from app.agent.postgres_checkpoint import PostgresAgentGraph, postgres_checkpoint_is_ready
from app.agent.runtime import AgentRuntime, open_agent_runtime
from app.agent.state import AgentState, AgentStatus, create_initial_state
from app.api import auth
from app.api.auth import require_principal, require_supervisor
from app.api.routes import agent as agent_routes
from app.core.config import Settings
from app.db.session import get_db
from app.models.agent_log import AgentRun
from app.models.approval import Approval
from app.models.approval_resume import ApprovalResumeJob
from app.models.asset import Asset
from app.models.enums import AgentRunStatus, ApprovalDecision
from app.models.principal import Principal
from app.models.work_order import WorkOrder
from app.schemas.actions import WorkOrderProposalInput
from app.schemas.agent_api import AgentApprovalDecisionRequest, AgentInvestigationStartRequest
from app.schemas.hitl import WorkOrderApprovalInterrupt
from app.services import durable_approvals as recovery
from app.services.agent_workflows import start_agent_investigation
from app.services.exceptions import AgentWorkflowStateError, WorkOrderServiceError
from app.services.work_orders import propose_work_order

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_POSTGRES_TESTS") != "1", reason="Requires the verified V2 test PostgreSQL."
)


def _graph(url):
    builder = StateGraph(AgentState)
    builder.add_node(recovery.APPROVAL_NODE, await_work_order_approval)
    builder.add_edge(START, recovery.APPROVAL_NODE)
    builder.add_edge(recovery.APPROVAL_NODE, END)
    return PostgresAgentGraph(builder.compile(), url)


def _proposal_request(asset_code, run_id):
    source_id = f"{asset_code}:vibration"
    citation = f"sensor:{source_id}"
    return WorkOrderProposalInput.model_validate(
        {
            "asset_code": asset_code,
            "title": "Inspect synthetic M3 pump",
            "description": "Synthetic inspection used only in the isolated V2 test database.",
            "priority": "low",
            "proposed_by": "m3-test",
            "idempotency_key": f"m3-fixture:{run_id}",
            "source_run_id": run_id,
            "requires_human_approval": True,
            "diagnosis": {
                "asset_code": asset_code,
                "outcome": "diagnosis",
                "summary": "Synthetic vibration.",
                "confidence": "medium",
                "confidence_rationale": "Deterministic fixture evidence.",
                "likely_causes": ["Synthetic coupling issue"],
                "evidence": [
                    {
                        "source_type": "sensor_analysis",
                        "source_id": source_id,
                        "summary": "Synthetic vibration evidence.",
                        "citation": citation,
                    }
                ],
                "recommended_actions": [],
                "safety_notes": ["Fixture only."],
            },
            "grounding_result": {
                "decision": "grounded",
                "original_outcome": "diagnosis",
                "final_outcome": "diagnosis",
                "matched_citations": [citation],
                "violations": [],
                "downgraded": False,
            },
        }
    )


@pytest.fixture
def durable_run():
    url = make_url(os.environ["V2_POSTGRES_TEST_URL"])
    assert not url.query and url.get_backend_name() == "postgresql"
    assert (url.host, url.port, url.database, url.username) == (
        "127.0.0.1",
        15432,
        "maintenance_copilot_v2_test",
        "maintenance_v2_test",
    )
    engine = create_engine(url, connect_args={"connect_timeout": 3})
    factory = sessionmaker(engine, expire_on_commit=False)
    try:
        with engine.connect() as connection:
            connection.execute(text("SET TRANSACTION READ ONLY"))
            assert connection.execute(text("SELECT current_database(), current_user")).one() == (
                url.database,
                url.username,
            )
        database_url = url.render_as_string(hide_password=False)
        assert postgres_checkpoint_is_ready(database_url)
        run_id = str(uuid4())
        tag = run_id[:8].upper()
        asset_code = f"M3{tag}-001"
        actor_ids = [str(uuid4()) for _ in range(3)]
        with factory.begin() as db:
            for idx, actor in enumerate(actor_ids):
                db.add(
                    Principal(
                        id=actor,
                        issuer="https://m3.test.invalid",
                        subject=actor,
                        role="operator" if idx == 2 else "supervisor",
                    )
                )
            db.flush()
            db.add(
                AgentRun(
                    id=run_id,
                    thread_id=run_id,
                    checkpoint_backend="postgres",
                    status=AgentRunStatus.RUNNING,
                    owner_id=actor_ids[2],
                    user_query="Synthetic M3 approval test",
                )
            )
            asset = Asset(
                asset_code=asset_code,
                name="Synthetic M3 pump",
                asset_type="pump",
                status="operational",
                criticality="low",
                location="M3 test only",
            )
            db.add(asset)
        request = _proposal_request(asset_code, run_id)
        with factory() as db:
            proposal = propose_work_order(
                db, request, work_order_number_factory=lambda: f"WO-M3-{tag}"
            )
            replay = propose_work_order(db, request)
            assert replay == proposal.model_copy(update={"created_new": False})
            assert db.get(WorkOrder, replay.work_order_id).source_run_id == run_id
        graph = _graph(database_url)
        state = create_initial_state("Synthetic M3 inspection", run_id=run_id)
        state["status"] = AgentStatus.WAITING_FOR_APPROVAL
        state["work_order_proposal"] = proposal
        state["approval_interrupt"] = WorkOrderApprovalInterrupt(
            run_id=run_id, thread_id=run_id, proposal=proposal
        )
        assert graph.invoke(state, config=recovery._config(run_id))["__interrupt__"]
        yield factory, database_url, run_id, actor_ids, proposal.approval_id
    finally:
        engine.dispose()


def _request(actor, decision=ApprovalDecision.APPROVED, version=1):
    return AgentApprovalDecisionRequest(
        decided_by=actor,
        request_version=version,
        decision=decision,
        decision_reason="Synthetic M3 decision",
    )


def test_m3_one_winner_and_one_resume_across_replicas(durable_run):
    factory, url, run_id, actors, approval_id = durable_run
    barrier = Barrier(2, timeout=10)

    def decide(request):
        with factory() as db:
            barrier.wait()
            try:
                return recovery.queue_approval(db, lambda: _graph(url), run_id, request)
            except AgentWorkflowStateError:
                return None

    with ThreadPoolExecutor(2) as workers:
        results = list(
            workers.map(
                decide, [_request(actors[0]), _request(actors[1], ApprovalDecision.REJECTED)]
            )
        )
    (winner,) = [outcome for outcome in results if outcome]
    assert winner.approval_sync == "pending"
    with factory() as db:
        retry = _request(winner.approval_decision.decided_by, winner.approval_decision.decision)
        assert (
            recovery.queue_approval(db, lambda: pytest.fail("retry accessed graph"), run_id, retry)
            == winner
        )
    with _graph(url).claim(run_id):
        recovery.reconcile_one(factory, _graph(url), run_id)
        with factory() as db:
            assert db.get(ApprovalResumeJob, run_id).attempts == 0
    recovery.reconcile_one(factory, _graph(url), run_id)
    recovery.reconcile_one(factory, _graph(url), run_id)
    with factory() as db:
        complete = recovery.queue_approval(
            db, lambda: pytest.fail("retry accessed graph"), run_id, retry
        )
        assert complete.approval_sync == "completed"
        assert complete.approval_decision == winner.approval_decision
        assert db.get(AgentRun, run_id).status == AgentRunStatus.COMPLETED
        assert db.get(ApprovalResumeJob, run_id).attempts == 1
        audit = db.get(Approval, approval_id)
        assert (
            audit.decided_by_principal_id == audit.decided_by == winner.approval_decision.decided_by
        )
        order = db.scalar(select(WorkOrder).where(WorkOrder.source_run_id == run_id))
        assert order.executed_at is None and order.execution_summary is None


class SimulatedExit(BaseException):
    pass


def test_m3_restart_finalizes_already_resumed_graph(durable_run, monkeypatch):
    factory, url, run_id, actors, _ = durable_run
    with factory() as db:
        recovery.queue_approval(db, lambda: _graph(url), run_id, _request(actors[0]))
    current_attempt = recovery._current_attempt

    def crash_before_finalization(db, job_run, attempt):
        if attempt == 1:
            raise SimulatedExit
        return current_attempt(db, job_run, attempt)

    with monkeypatch.context() as patch:
        patch.setattr(recovery, "_current_attempt", crash_before_finalization)
        with pytest.raises(SimulatedExit):
            recovery.reconcile_one(factory, _graph(url), run_id)
    assert _graph(url).get_state(recovery._config(run_id)).next == ()
    with factory.begin() as db:
        job = db.get(ApprovalResumeJob, run_id)
        assert job.state == "pending"
        job.available_at = datetime.now(UTC) - timedelta(seconds=1)
    recovery.reconcile_one(factory, _graph(url), run_id)
    with factory() as db:
        assert db.get(ApprovalResumeJob, run_id).state == "completed"


def test_m3_wrong_interrupt_is_blocked_without_overwriting_audit(durable_run):
    factory, url, run_id, actors, approval_id = durable_run
    with factory() as db:
        recovery.queue_approval(db, lambda: _graph(url), run_id, _request(actors[0]))
    with factory.begin() as db:
        db.get(ApprovalResumeJob, run_id).interrupt_id = "different-interrupt"
    recovery.reconcile_one(factory, _graph(url), run_id)
    with factory() as db:
        job = db.get(ApprovalResumeJob, run_id)
        assert job.state == "blocked" and job.error_code == "checkpoint_mismatch"
        assert db.get(Approval, approval_id).decided_by_principal_id == actors[0]
    assert _graph(url).get_state(recovery._config(run_id)).interrupts


def test_m3_rejects_stale_expired_and_unauthorized_decisions(durable_run):
    factory, url, run_id, actors, approval_id = durable_run
    with factory() as db, pytest.raises(AgentWorkflowStateError):
        recovery.queue_approval(
            db, lambda: pytest.fail("unauthorized graph access"), run_id, _request(actors[2])
        )
    with factory() as db, pytest.raises(WorkOrderServiceError):
        recovery.queue_approval(db, lambda: _graph(url), run_id, _request(actors[0], version=2))
    with factory.begin() as db:
        db.get(Approval, approval_id).expires_at = datetime.now(UTC) - timedelta(seconds=1)
    with factory() as db, pytest.raises(WorkOrderServiceError):
        recovery.queue_approval(db, lambda: _graph(url), run_id, _request(actors[0]))
    with factory() as db:
        assert db.get(Approval, approval_id).decision == ApprovalDecision.PENDING
        assert db.get(ApprovalResumeJob, run_id) is None


def test_m3_approval_http_contract(durable_run, monkeypatch):
    factory, url, run_id, actors, _ = durable_run
    app = FastAPI()
    app.include_router(agent_routes.router)
    with factory() as db:
        actor = db.get(Principal, actors[0])

    def database():
        with factory() as db:
            yield db

    app.dependency_overrides.update(
        {get_db: database, require_supervisor: lambda: actor, require_principal: lambda: actor}
    )
    monkeypatch.setattr(
        agent_routes, "get_settings", lambda: Settings(langgraph_checkpoint_backend="postgres")
    )
    monkeypatch.setattr(agent_routes, "get_agent_graph", lambda _: _graph(url))
    path = f"/agent/runs/{run_id}"
    payload = _request(actors[0]).model_dump(exclude={"decided_by"}, mode="json")
    with TestClient(app) as client:
        accepted = client.post(path + "/approval", json=payload)
        assert accepted.status_code == 202
        assert client.get(path).json() == accepted.json()
        assert (
            client.post(path + "/approval", json={**payload, "decision": "rejected"}).status_code
            == 409
        )
        recovery.reconcile_one(factory, _graph(url), run_id)
        retry = client.post(path + "/approval", json=payload)
        assert retry.status_code == 200 and retry.json()["approval_sync"] == "completed"
        assert client.get(path).json()["status"] == "completed"


def test_m3_commit_failure_leaves_no_decision_or_resume_job(durable_run, monkeypatch):
    factory, url, run_id, actors, approval_id = durable_run
    decide = recovery.decide_work_order_approval

    def fail_after_decision(*args, **kwargs):
        decide(*args, **kwargs)
        raise SimulatedExit

    with monkeypatch.context() as patch:
        patch.setattr(recovery, "decide_work_order_approval", fail_after_decision)
        with factory() as db, pytest.raises(SimulatedExit):
            recovery.queue_approval(db, lambda: _graph(url), run_id, _request(actors[0]))
    with factory() as db:
        assert db.get(Approval, approval_id).decision == ApprovalDecision.PENDING
        assert db.get(ApprovalResumeJob, run_id) is None
    with factory() as db:
        assert (
            recovery.queue_approval(
                db, lambda: _graph(url), run_id, _request(actors[0])
            ).approval_sync
            == "pending"
        )


def test_m3_transient_resume_failure_and_background_restart(durable_run, monkeypatch):
    factory, url, run_id, actors, _ = durable_run
    with factory() as db:
        recovery.queue_approval(db, lambda: _graph(url), run_id, _request(actors[0]))
    working_store = _graph(url)

    def fail_to_resume(*args, **kwargs):
        raise OSError("Synthetic connection interruption")

    @contextmanager
    def failing_claim(requested_id):
        with working_store.claim(requested_id) as graph:
            with monkeypatch.context() as patch:
                patch.setattr(graph, "invoke", fail_to_resume)
                yield graph

    with monkeypatch.context() as patch:
        failing_store = _graph(url)
        patch.setattr(failing_store, "claim", failing_claim)
        recovery.reconcile_one(factory, failing_store, run_id)
    with factory.begin() as db:
        job = db.get(ApprovalResumeJob, run_id)
        assert job.state == "pending" and job.error_code == "retryable_failure"
        job.available_at = datetime.now(UTC) - timedelta(seconds=1)

    @contextmanager
    def runtime_factory():
        yield AgentRuntime(graph=_graph(url))

    monkeypatch.setattr(api_main, "SessionLocal", factory)
    monkeypatch.setattr(
        api_main, "get_settings", lambda: Settings(langgraph_checkpoint_backend="postgres")
    )
    monkeypatch.setattr(api_main, "due_approval_runs", lambda _: [run_id])
    with TestClient(api_main.create_app(runtime_factory=runtime_factory)):
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            with factory() as db:
                if db.get(ApprovalResumeJob, run_id).state == "completed":
                    break
            time.sleep(0.05)
        else:
            pytest.fail("Background reconciliation did not complete after restart")


def test_m3_authenticated_approval_recovers_after_restart_without_model(durable_run, monkeypatch):
    factory, url, run_id, actors, approval_id = durable_run
    issuer = "https://m3.test.invalid"
    settings = Settings(
        _env_file=None,
        database_url=url,
        langgraph_checkpoint_backend="postgres",
        llm_provider="openai",
        openai_api_key=None,
        auth_issuer=issuer,
        auth_jwks_url=f"{issuer}/jwks",
    )
    # The shared test database retains unrelated legacy fixtures. Legacy cutover
    # gating is covered separately from this PostgreSQL-only recovery test.
    monkeypatch.setattr("app.agent.runtime.active_legacy_runs", lambda _: 0)
    monkeypatch.setattr(
        "app.agent.runtime.create_chat_model",
        lambda _: pytest.fail("Deterministic approval accessed the LLM provider"),
    )
    for module in (agent_routes, api_main, auth):
        monkeypatch.setattr(module, "get_settings", lambda: settings)
    monkeypatch.setattr(api_main, "SessionLocal", factory)
    monkeypatch.setattr(api_main, "due_approval_runs", lambda _: [])
    key = Ed25519PrivateKey.generate()
    jwk = jwt.PyJWK.from_dict(
        {**jwt.algorithms.OKPAlgorithm.to_jwk(key.public_key(), as_dict=True), "kid": "m3-test"}
    )
    monkeypatch.setattr(
        auth, "_jwks_client", lambda _: SimpleNamespace(get_signing_keys=lambda: [jwk])
    )

    def headers(actor, purpose, signing_key=key):
        now = int(datetime.now(UTC).timestamp())
        claims = {
            "iss": issuer,
            "aud": settings.auth_audience,
            "sub": actor,
            "iat": now,
            "exp": now + 60,
            "purpose": purpose,
        }
        if purpose == "approval":
            claims["run_id"] = run_id
        token = jwt.encode(claims, signing_key, algorithm="EdDSA", headers={"kid": "m3-test"})
        return {"Authorization": f"Bearer {token}"}

    def database():
        with factory() as db:
            yield db

    def app():
        instance = api_main.create_app(
            runtime_factory=lambda: open_agent_runtime(settings, session_factory=factory)
        )
        instance.dependency_overrides[get_db] = database
        return instance

    path = f"/agent/runs/{run_id}/approval"
    payload = _request(actors[0]).model_dump(exclude={"decided_by"}, mode="json")
    supervisor = headers(actors[0], "approval")
    with TestClient(app()) as client:
        assert client.post(path, json=payload).status_code == 401
        assert client.post(path, json=payload, headers=headers(actors[0], "api")).status_code == 403
        assert (
            client.post(path, json=payload, headers=headers(actors[2], "approval")).status_code
            == 403
        )
        forged = headers(actors[0], "approval", Ed25519PrivateKey.generate())
        assert client.post(path, json=payload, headers=forged).status_code == 401
        assert client.post(path, json=payload, headers=supervisor).status_code == 202

    monkeypatch.setattr(api_main, "due_approval_runs", lambda _: [run_id])
    with TestClient(app()) as restarted:
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            retry = restarted.post(path, json=payload, headers=supervisor)
            if retry.status_code == 200:
                assert retry.json()["approval_sync"] == "completed"
                break
            assert retry.status_code == 202
            time.sleep(0.05)
        else:
            pytest.fail("Credential-free restart did not finish the approval")
        conflict = restarted.post(
            path, json={**payload, "decision": "rejected"}, headers=supervisor
        )
        assert conflict.status_code == 409

    with factory() as db:
        assert db.get(Approval, approval_id).decided_by_principal_id == actors[0]
        assert db.get(ApprovalResumeJob, run_id).attempts == 1
        (order,) = db.scalars(select(WorkOrder).where(WorkOrder.source_run_id == run_id)).all()
        assert order.executed_at is None


def test_m3_recovery_leaves_inference_pending_without_executing_it(durable_run, monkeypatch):
    factory, url, run_id, actors, approval_id = durable_run
    with factory() as db:
        recovery.queue_approval(db, lambda: _graph(url), run_id, _request(actors[0]))

    def unexpected_inference(_state):
        pytest.fail("Recovery executed an inference node")

    builder = StateGraph(AgentState)
    builder.add_node(recovery.APPROVAL_NODE, await_work_order_approval)
    builder.add_node("call_model", unexpected_inference)
    builder.add_edge(START, recovery.APPROVAL_NODE)
    builder.add_edge(recovery.APPROVAL_NODE, "call_model")
    builder.add_edge("call_model", END)
    graph = PostgresAgentGraph(builder.compile(), url)
    current_attempt = recovery._current_attempt

    def crash_before_reporting(db, job_run, attempt):
        if attempt == 1:
            raise SimulatedExit
        return current_attempt(db, job_run, attempt)

    with monkeypatch.context() as patch:
        patch.setattr(recovery, "_current_attempt", crash_before_reporting)
        with pytest.raises(SimulatedExit):
            recovery.reconcile_one(factory, graph, run_id)
    assert graph.get_state(recovery._config(run_id)).next == ("call_model",)
    with factory.begin() as db:
        job = db.get(ApprovalResumeJob, run_id)
        assert job.state == "pending" and job.error_code is None
        job.available_at = datetime.now(UTC) - timedelta(seconds=1)

    recovery.reconcile_one(factory, graph, run_id)
    with factory.begin() as db:
        job = db.get(ApprovalResumeJob, run_id)
        assert job.state == "pending" and job.error_code == recovery.INFERENCE_REQUIRED
        assert job.attempts == 2
        assert db.get(Approval, approval_id).decided_by_principal_id == actors[0]
        job.available_at = datetime.now(UTC) - timedelta(seconds=1)
    assert run_id not in recovery.due_approval_runs(factory)
    recovery.reconcile_one(factory, graph, run_id)
    with factory() as db:
        assert db.get(ApprovalResumeJob, run_id).attempts == 2
        receipt = recovery.queue_approval(
            db,
            lambda: pytest.fail("An identical retry accessed the graph"),
            run_id,
            _request(actors[0]),
        )
        assert receipt.approval_sync == "pending"
        assert receipt.approval_decision.decided_by == actors[0]


def test_m3_initial_response_cannot_overwrite_a_later_sql_status(durable_run):
    factory, _, _, actors, _ = durable_run
    run_id = str(uuid4())
    finalized_at = datetime.now(UTC)

    class FinishingGraph:
        def invoke(self, state, *, config):
            with factory.begin() as database:
                run = database.get(AgentRun, run_id)
                run.status = AgentRunStatus.COMPLETED
                run.completed_at = finalized_at
            return {"status": AgentStatus.FAILED}

    with factory() as db:
        start_agent_investigation(
            db,
            FinishingGraph(),
            AgentInvestigationStartRequest(user_query="Synthetic timing check"),
            owner_id=actors[2],
            checkpoint_backend="postgres",
            run_id_factory=lambda: run_id,
        )
    with factory() as db:
        run = db.get(AgentRun, run_id)
        assert run.status == AgentRunStatus.COMPLETED and run.completed_at == finalized_at
