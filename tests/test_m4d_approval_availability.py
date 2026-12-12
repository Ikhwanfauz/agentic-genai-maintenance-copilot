from datetime import UTC, datetime, timedelta
from unittest.mock import Mock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from langgraph.types import Interrupt, StateSnapshot
from sqlalchemy.orm import Session

from app.api.auth import require_principal
from app.api.routes import agent
from app.db.session import get_db
from app.models.agent_log import AgentRun
from app.models.approval import Approval
from app.models.enums import AgentRunStatus, ApprovalDecision, WorkOrderStatus
from app.models.principal import Principal, PrincipalRole
from app.models.work_order import WorkOrder
from app.schemas.actions import WorkOrderApprovalDecisionOutput, WorkOrderProposalOutput
from app.schemas.agent_api import AgentRunResponse, ApprovalReceipt
from app.schemas.hitl import WorkOrderApprovalInterrupt
from app.services import durable_approvals

NOW = datetime(2026, 12, 7, 15, tzinfo=UTC)
RUN = "f1e164df-e97b-4eca-a56b-d1d93b181cb8"
PATH = f"/agent/runs/{RUN}"


@pytest.fixture
def case(monkeypatch):
    principal = Principal(id="supervisor-fixture", role=PrincipalRole.SUPERVISOR, active=True)
    run = AgentRun(
        id=RUN,
        thread_id=RUN,
        owner_id="operator-fixture",
        checkpoint_backend="postgres",
        status=AgentRunStatus.WAITING_FOR_APPROVAL,
    )
    proposal = WorkOrderProposalOutput(
        asset_code="P-101",
        work_order_id=4,
        work_order_number="WO-FIXTURE",
        title="Inspect the synthetic pump",
        description="Synthetic inspection for an approval availability test.",
        priority="low",
        revision=2,
        proposed_by="fixture-operator",
        idempotency_key="fixture-binding",
        approval_id=6,
        request_version=2,
        created_new=True,
    )
    interrupt = WorkOrderApprovalInterrupt(run_id=RUN, thread_id=RUN, proposal=proposal)
    detail = AgentRunResponse(
        run_id=RUN,
        thread_id=RUN,
        status=AgentRunStatus.WAITING_FOR_APPROVAL,
        started_at=NOW,
        work_order_proposal=proposal,
        approval_interrupt=interrupt,
    )
    graph = Mock()
    graph.get_state.return_value = StateSnapshot(
        values={
            "run_id": RUN,
            "thread_id": RUN,
            "status": "waiting_for_approval",
            "work_order_proposal": proposal,
        },
        next=(durable_approvals.APPROVAL_NODE,),
        config={"configurable": {"thread_id": RUN, "checkpoint_id": "fixture-checkpoint"}},
        metadata=None,
        created_at=None,
        parent_config=None,
        tasks=(),
        interrupts=(Interrupt(interrupt.model_dump(), id="fixture-interrupt"),),
    )
    work = WorkOrder(
        id=4,
        source_run_id=RUN,
        work_order_number=proposal.work_order_number,
        idempotency_key=proposal.idempotency_key,
        revision=2,
        status=WorkOrderStatus.PENDING_APPROVAL,
    )
    approval = Approval(
        id=6,
        work_order_id=4,
        request_version=2,
        approval_scope="execute_work_order",
        decision=ApprovalDecision.PENDING,
        expires_at=NOW + timedelta(minutes=10),
    )
    database = Mock(spec=Session)
    database.scalar.return_value = RUN
    database.get.return_value = run
    database.execute.return_value.one_or_none.return_value = (work, approval)
    receipt = Mock(return_value=None)
    app = FastAPI()
    app.include_router(agent.router)
    app.dependency_overrides[require_principal] = lambda: principal
    app.dependency_overrides[get_db] = lambda: database
    monkeypatch.setattr(
        agent, "get_settings", lambda: Mock(langgraph_checkpoint_backend="postgres")
    )
    monkeypatch.setattr(agent, "approval_receipt", receipt)
    monkeypatch.setattr(agent, "get_agent_graph", lambda _: graph)
    monkeypatch.setattr(agent, "get_agent_run", lambda *args, **kwargs: detail)
    monkeypatch.setattr(durable_approvals, "utc_now", lambda: NOW)
    with TestClient(app) as client:
        yield client, principal, run, work, approval, graph, database, receipt
    database.commit.assert_not_called()
    database.flush.assert_not_called()
    graph.invoke.assert_not_called()


def test_available_returns_only_version_and_expiry(case):
    client, _, _, _, _, _, database, _ = case
    response = client.get(PATH)
    assert response.status_code == 200
    assert response.json()["approval_availability"] == {
        "state": "available",
        "request_version": 2,
        "expires_at": "2026-12-07T15:10:00Z",
    }
    assert database.execute.call_args.args[0]._for_update_arg is None


@pytest.mark.parametrize(
    ("change", "state"),
    [
        ("deadline", "expired"),
        ("persisted_expiry", "expired"),
        ("recorded", "already_decided"),
        ("stale_version", "unavailable"),
        ("wrong_work_order", "unavailable"),
        ("owner_removed", "unavailable"),
        ("wrong_thread", "unavailable"),
        ("missing_interrupt", "unavailable"),
        ("checkpoint_unavailable", "unavailable"),
        ("revoked_approval", "unavailable"),
        ("operator", "unavailable"),
    ],
)
def test_checkpoint_pending_does_not_override_persisted_state(case, change, state):
    client, principal, run, work, approval, graph, database, _ = case
    match change:
        case "deadline":
            approval.expires_at = NOW
        case "persisted_expiry":
            approval.decision = ApprovalDecision.EXPIRED
        case "recorded":
            approval.decision = ApprovalDecision.APPROVED
            work.status = WorkOrderStatus.APPROVED
        case "stale_version":
            work.revision = 3
        case "wrong_work_order":
            work.source_run_id = "other-run"
        case "owner_removed":
            run.owner_id = None
        case "wrong_thread":
            run.thread_id = "legacy-thread"
        case "missing_interrupt":
            graph.get_state.return_value = graph.get_state.return_value._replace(interrupts=())
        case "checkpoint_unavailable":
            graph.get_state.side_effect = RuntimeError("Fixture checkpoint unavailable")
        case "revoked_approval":
            approval.decision = ApprovalDecision.REVOKED
        case "operator":
            principal.role = PrincipalRole.OPERATOR
    response = client.get(PATH)
    assert response.status_code == 200
    assert response.json()["approval_availability"] == {"state": state}
    if change in (
        "wrong_thread",
        "owner_removed",
        "operator",
        "missing_interrupt",
        "checkpoint_unavailable",
    ):
        database.execute.assert_not_called()


def test_run_access_denial_precedes_receipt_and_checkpoint_reads(case):
    client, _, _, _, _, graph, database, receipt = case
    database.scalar.return_value = None
    assert client.get(PATH).status_code == 404
    receipt.assert_not_called()
    graph.get_state.assert_not_called()


@pytest.mark.parametrize("sync", ["pending", "blocked", "completed"])
def test_recorded_receipt_precedes_pending_checkpoint(case, sync):
    client, _, _, _, _, graph, database, read_receipt = case
    receipt = ApprovalReceipt(
        run_id=RUN,
        approval_sync=sync,
        approval_decision=WorkOrderApprovalDecisionOutput(
            work_order_id=4,
            work_order_number="WO-FIXTURE",
            approval_id=6,
            request_version=2,
            decision="approved",
            work_order_status="approved",
            decided_by="fixture-supervisor",
            decided_at=NOW,
            decision_reason="Synthetic work order decision.",
            decision_applied=True,
        ),
    )
    read_receipt.return_value = receipt
    response = client.get(PATH)
    assert response.status_code == 200
    if sync == "completed":
        assert response.json()["approval_availability"] == {"state": "already_decided"}
        assert response.json()["approval_sync"] == "completed"
    else:
        assert response.json() == receipt.model_dump(mode="json")
    database.execute.assert_not_called()
    graph.get_state.assert_not_called()
