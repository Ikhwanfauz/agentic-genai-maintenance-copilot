"""Repair durable local-demo starts without running any graph nodes."""

from collections.abc import Callable

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent.postgres_checkpoint import PostgresAgentGraph, claim_checkpoint
from app.core.privacy import INTERRUPTED_BEFORE_CHECKPOINT, INTERRUPTED_START, REFUNDED_START
from app.models.agent_log import AgentRun, AgentStep, ToolCall
from app.models.approval import Approval
from app.models.approval_resume import ApprovalResumeJob
from app.models.enums import AgentRunStatus, ApprovalDecision, WorkOrderStatus
from app.models.model_usage import ModelCallAttempt
from app.models.principal import RecruiterDemoSession
from app.models.work_order import WorkOrder
from app.services.agent_workflows import (
    _duration_ms,
    _restore_utc_timestamp,
    _validate_graph_result,
    utc_now,
)
from app.services.durable_approvals import (
    _checkpoint_proposal,
    _config,
    _pending_interrupt,
    _verify_binding,
)
from app.services.exceptions import AgentWorkflowStateError


def recover_offline_starts(
    session_factory: Callable[[], Session],
    database_url: str,
    graph_factory: Callable[[], PostgresAgentGraph],
) -> None:
    with session_factory() as database:
        candidates = list(
            database.scalars(
                select(AgentRun.id).where(
                    AgentRun.status == AgentRunStatus.RUNNING,
                    AgentRun.checkpoint_backend == "postgres",
                    AgentRun.owner_id.is_not(None),
                    AgentRun.thread_id == AgentRun.id,
                )
            )
        )
    for run_id in candidates:
        with claim_checkpoint(database_url, run_id) as connection:
            if connection is None:
                continue
            with session_factory() as database:
                run = database.get(AgentRun, run_id, with_for_update=True)
                if (
                    run is None
                    or run.status != AgentRunStatus.RUNNING
                    or run.checkpoint_backend != "postgres"
                    or run.thread_id != run_id
                    or run.owner_id is None
                    or database.get(ApprovalResumeJob, run_id) is not None
                ):
                    continue
                if run.demo_session_id is not None:
                    scope = database.get(RecruiterDemoSession, run.demo_session_id)
                    if scope is None or scope.principal_id != run.owner_id:
                        continue

                records = connection.execute(
                    """SELECT EXISTS (SELECT 1 FROM checkpoints WHERE thread_id = %s)
                        OR EXISTS (SELECT 1 FROM checkpoint_writes WHERE thread_id = %s)
                        OR EXISTS (SELECT 1 FROM checkpoint_blobs WHERE thread_id = %s)
                        AS present""",
                    (run_id, run_id, run_id),
                ).fetchone()
                has_checkpoint = records is None or records["present"]
                work_order = database.scalar(
                    select(WorkOrder).where(WorkOrder.source_run_id == run_id)
                )
                if has_checkpoint:
                    snapshot = graph_factory().bind_claimed(connection).get_state(_config(run_id))
                    if work_order is not None and _has_durable_pause(
                        database, snapshot, run_id, work_order
                    ):
                        run.status = AgentRunStatus.WAITING_FOR_APPROVAL
                        database.commit()
                        continue
                    if work_order is None and _restore_durable_completion(run, snapshot):
                        database.commit()
                        continue

                # Only the absence of all durable progress can refund the slot.
                refund = (
                    not has_checkpoint
                    and work_order is None
                    and not any(
                        database.scalar(select(column).where(column == run_id).limit(1))
                        for column in (AgentStep.run_id, ToolCall.run_id, ModelCallAttempt.run_id)
                    )
                )
                run.status = AgentRunStatus.FAILED
                run.completed_at = utc_now()
                run.duration_ms = _duration_ms(
                    _restore_utc_timestamp(run.started_at), run.completed_at
                )
                run.error_type = REFUNDED_START if refund else "interrupted_start"
                run.error_message = INTERRUPTED_BEFORE_CHECKPOINT if refund else INTERRUPTED_START
                database.commit()


def _has_durable_pause(database: Session, snapshot, run_id: str, work_order: WorkOrder) -> bool:
    try:
        proposal = _checkpoint_proposal(snapshot, run_id)
        _pending_interrupt(snapshot, run_id, proposal)
        approval = database.get(Approval, proposal.approval_id)
        if (
            approval is None
            or approval.decision != ApprovalDecision.PENDING
            or work_order.status != WorkOrderStatus.PENDING_APPROVAL
        ):
            return False
        _verify_binding(work_order, approval, run_id, proposal)
        return True
    except (AgentWorkflowStateError, ValidationError):
        return False


def _restore_durable_completion(run: AgentRun, snapshot) -> bool:
    values = snapshot.values
    if (
        snapshot.next
        or snapshot.interrupts
        or values.get("run_id") != run.id
        or values.get("thread_id") != run.thread_id
        or snapshot.config.get("configurable", {}).get("thread_id") != run.thread_id
    ):
        return False
    try:
        status, diagnosis, proposal, interrupt, decision, error = _validate_graph_result(values)
    except (KeyError, ValueError):
        return False
    if status not in (AgentRunStatus.COMPLETED, AgentRunStatus.ABSTAINED) or (
        any((proposal, interrupt, decision, error)) or diagnosis is None
    ):
        return False
    run.status = status
    run.final_response = diagnosis.summary
    run.completed_at = utc_now()
    run.duration_ms = _duration_ms(_restore_utc_timestamp(run.started_at), run.completed_at)
    return True
