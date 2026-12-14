import logging
from collections.abc import Callable, Mapping
from datetime import datetime, timedelta
from hashlib import sha256

from langgraph.types import Command, StateSnapshot
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.agent.postgres_checkpoint import PostgresAgentGraph
from app.models.agent_log import AgentRun
from app.models.approval import Approval
from app.models.approval_resume import ApprovalResumeJob
from app.models.enums import AgentRunStatus, ApprovalDecision, WorkOrderStatus
from app.models.principal import Principal, PrincipalRole
from app.models.work_order import WorkOrder
from app.schemas.actions import (
    WorkOrderApprovalDecisionInput,
    WorkOrderApprovalDecisionOutput,
    WorkOrderProposalOutput,
)
from app.schemas.agent_api import (
    AgentApprovalDecisionRequest,
    AgentRunResponse,
    ApprovalAvailability,
    ApprovalReceipt,
    AvailableApproval,
    UnavailableApproval,
)
from app.schemas.diagnosis import MaintenanceDiagnosis
from app.schemas.hitl import WorkOrderApprovalInterrupt, WorkOrderApprovalResume
from app.services.agent_workflows import AgentGraph, _duration_ms, _restore_utc_timestamp, utc_now
from app.services.approvals import _build_decision_output, decide_work_order_approval
from app.services.exceptions import (
    AgentWorkflowPersistenceError,
    AgentWorkflowStateError,
    ApprovalAuthorizationError,
)

logger = logging.getLogger(__name__)
MAX_ATTEMPTS = 5
APPROVAL_NODE = "await_work_order_approval"
INFERENCE_REQUIRED = "model_inference_required"


def _config(run_id: str) -> dict:
    return {"configurable": {"thread_id": run_id}}


def _checkpoint_proposal(snapshot: StateSnapshot, run_id: str) -> WorkOrderProposalOutput:
    values = snapshot.values
    if (
        not isinstance(values, Mapping)
        or values.get("run_id") != run_id
        or values.get("thread_id") != run_id
        or snapshot.config.get("configurable", {}).get("thread_id") != run_id
        or snapshot.config.get("configurable", {}).get("checkpoint_ns", "") != ""
    ):
        raise AgentWorkflowStateError("Checkpoint does not match the authorized run.")
    return WorkOrderProposalOutput.model_validate(values.get("work_order_proposal"))


def _pending_interrupt(
    snapshot: StateSnapshot, run_id: str, proposal: WorkOrderProposalOutput
) -> tuple[str, str]:
    if (
        snapshot.values.get("status") != AgentRunStatus.WAITING_FOR_APPROVAL
        or snapshot.next != (APPROVAL_NODE,)
        or len(snapshot.interrupts) != 1
    ):
        raise AgentWorkflowStateError("Checkpoint has no matching pending interrupt.")
    interrupt = snapshot.interrupts[0]
    message = WorkOrderApprovalInterrupt.model_validate(interrupt.value)
    checkpoint_id = snapshot.config["configurable"].get("checkpoint_id")
    if (
        message.run_id != run_id
        or message.thread_id != run_id
        or message.proposal != proposal
        or not isinstance(checkpoint_id, str)
        or not 0 < len(checkpoint_id) <= 128
        or not 0 < len(interrupt.id) <= 128
    ):
        raise AgentWorkflowStateError("Checkpoint interrupt identity is invalid.")
    return checkpoint_id, interrupt.id


def _descends_from_approval(
    graph, snapshot: StateSnapshot, run_id: str, checkpoint_id: str
) -> bool:
    for _ in range(8):
        parent = snapshot.parent_config
        if parent is None:
            return False
        config = parent.get("configurable", {})
        if config.get("thread_id") != run_id or config.get("checkpoint_ns", "") != "":
            return False
        if config.get("checkpoint_id") == checkpoint_id:
            return True
        snapshot = graph.get_state(parent)
    return False


def _verify_binding(
    work_order: WorkOrder, approval: Approval, run_id: str, proposal: WorkOrderProposalOutput
) -> None:
    if (
        work_order.source_run_id != run_id
        or work_order.id != proposal.work_order_id
        or work_order.work_order_number != proposal.work_order_number
        or work_order.idempotency_key != proposal.idempotency_key
        or work_order.revision != proposal.revision
        or approval.id != proposal.approval_id
        or approval.work_order_id != work_order.id
        or approval.request_version != proposal.request_version
        or approval.approval_scope != proposal.approval_scope
    ):
        raise AgentWorkflowStateError("Proposal does not match the persisted approval binding.")


def _load_decision(
    database: Session, job: ApprovalResumeJob
) -> tuple[Approval, WorkOrder, WorkOrderApprovalDecisionOutput]:
    approval = database.get(Approval, job.approval_id)
    work_order = database.get(WorkOrder, approval.work_order_id) if approval else None
    if (
        approval is None
        or work_order is None
        or work_order.source_run_id != job.run_id
        or approval.decided_by_principal_id is None
        or approval.decided_by != approval.decided_by_principal_id
        or work_order.revision != approval.request_version
        or (approval.decision, work_order.status)
        not in (
            (ApprovalDecision.APPROVED, WorkOrderStatus.APPROVED),
            (ApprovalDecision.REJECTED, WorkOrderStatus.REJECTED),
        )
    ):
        raise AgentWorkflowStateError("Committed approval identity or outcome is inconsistent.")
    return approval, work_order, _build_decision_output(work_order, approval, decision_applied=True)


def _receipt(job: ApprovalResumeJob, decision: WorkOrderApprovalDecisionOutput) -> ApprovalReceipt:
    return ApprovalReceipt(run_id=job.run_id, approval_sync=job.state, approval_decision=decision)


def approval_receipt(database: Session, run_id: str) -> ApprovalReceipt | None:
    job = database.get(ApprovalResumeJob, run_id)
    return _receipt(job, _load_decision(database, job)[2]) if job else None


def read_approval_availability(
    database: Session,
    graph: AgentGraph,
    detail: AgentRunResponse,
) -> ApprovalAvailability:
    """Read an advisory eligibility snapshot for a scoped Supervisor run."""
    unavailable = UnavailableApproval(state="unavailable")
    if detail.status != AgentRunStatus.WAITING_FOR_APPROVAL or detail.approval_decision is not None:
        return unavailable
    run = database.get(AgentRun, detail.run_id, populate_existing=True)
    if (
        run is None
        or run.owner_id is None
        or run.checkpoint_backend != "postgres"
        or run.thread_id != run.id
        or detail.thread_id != run.id
        or run.status not in (AgentRunStatus.RUNNING, AgentRunStatus.WAITING_FOR_APPROVAL)
        or detail.approval_interrupt is None
    ):
        return unavailable

    # Recheck the current interrupt before offering an action based on the detail snapshot.
    try:
        snapshot = graph.get_state(_config(run.id))
    except Exception as error:
        logger.warning("Approval checkpoint recheck unavailable (%s)", type(error).__name__)
        return unavailable
    if not isinstance(snapshot, StateSnapshot):
        return unavailable
    try:
        proposal = _checkpoint_proposal(snapshot, run.id)
        _pending_interrupt(snapshot, run.id, proposal)
        if proposal != detail.work_order_proposal or proposal != detail.approval_interrupt.proposal:
            return unavailable
        bound = database.execute(
            select(WorkOrder, Approval)
            .join(Approval, Approval.work_order_id == WorkOrder.id)
            .where(WorkOrder.id == proposal.work_order_id, Approval.id == proposal.approval_id)
        ).one_or_none()
        if bound is None:
            return unavailable
        work_order, approval = bound
        _verify_binding(work_order, approval, run.id, proposal)
    except (AgentWorkflowStateError, ValidationError):
        return unavailable
    except SQLAlchemyError as error:
        raise AgentWorkflowPersistenceError("Approval availability could not be read.") from error

    if work_order.revision != approval.request_version:
        return unavailable
    if approval.decision == ApprovalDecision.EXPIRED:
        return UnavailableApproval(state="expired")
    if (approval.decision, work_order.status) in (
        (ApprovalDecision.APPROVED, WorkOrderStatus.APPROVED),
        (ApprovalDecision.REJECTED, WorkOrderStatus.REJECTED),
    ):
        return UnavailableApproval(state="already_decided")
    if (
        approval.decision != ApprovalDecision.PENDING
        or work_order.status != WorkOrderStatus.PENDING_APPROVAL
    ):
        return unavailable
    expires_at = _restore_utc_timestamp(approval.expires_at) if approval.expires_at else None
    if expires_at is not None and expires_at <= utc_now():
        return UnavailableApproval(state="expired")
    return AvailableApproval(request_version=approval.request_version, expires_at=expires_at)


def queue_approval(
    database: Session,
    graph_factory: Callable[[], PostgresAgentGraph],
    run_id: str,
    request: AgentApprovalDecisionRequest,
) -> ApprovalReceipt:
    digest = sha256(request.model_dump_json().encode()).hexdigest()
    try:
        supervisor = database.scalar(
            select(Principal)
            .where(Principal.id == request.decided_by)
            .with_for_update(read=True)
            .execution_options(populate_existing=True)
        )
        if (
            supervisor is None
            or not supervisor.active
            or supervisor.role != PrincipalRole.SUPERVISOR
        ):
            raise ApprovalAuthorizationError("Supervisor may no longer decide this approval.")
        run = database.scalar(select(AgentRun).where(AgentRun.id == run_id).with_for_update())
        if run is None or run.checkpoint_backend != "postgres" or run.thread_id != run_id:
            raise AgentWorkflowStateError("Run has no verified PostgreSQL checkpoint binding.")
        job = database.get(ApprovalResumeJob, run_id)
        if job is not None:
            approval, _, output = _load_decision(database, job)
            if job.request_digest != digest or approval.decided_by_principal_id != supervisor.id:
                raise AgentWorkflowStateError("Approval conflicts with the recorded decision.")
            return _receipt(job, output)

        # RUNNING covers a crash after the pause was saved but before SQL was updated.
        if run.status not in (AgentRunStatus.RUNNING, AgentRunStatus.WAITING_FOR_APPROVAL):
            raise AgentWorkflowStateError("Run is not accepting decisions.")
        # The existing runtime may initialize asynchronously with respect to other routes;
        # this read never invokes the graph or advances a checkpoint.
        snapshot = graph_factory().get_state(_config(run_id))
        proposal = _checkpoint_proposal(snapshot, run_id)
        checkpoint_id, interrupt_id = _pending_interrupt(snapshot, run_id, proposal)
        work_order = database.scalar(
            select(WorkOrder).where(WorkOrder.id == proposal.work_order_id).with_for_update()
        )
        approval = database.scalar(
            select(Approval).where(Approval.id == proposal.approval_id).with_for_update()
        )
        if work_order is None or approval is None or approval.decision != ApprovalDecision.PENDING:
            raise AgentWorkflowStateError("Run has no matching pending approval.")
        _verify_binding(work_order, approval, run_id, proposal)
        output = decide_work_order_approval(
            database,
            WorkOrderApprovalDecisionInput(work_order_id=work_order.id, **request.model_dump()),
            actor_id=supervisor.id,
            commit=False,
        )
        job = ApprovalResumeJob(
            run_id=run_id,
            approval_id=approval.id,
            checkpoint_id=checkpoint_id,
            interrupt_id=interrupt_id,
            request_digest=digest,
            state="pending",
            available_at=utc_now(),
        )
        run.status = AgentRunStatus.WAITING_FOR_APPROVAL
        database.add(job)
        database.commit()
        return _receipt(job, output)
    except ValidationError as error:
        raise AgentWorkflowStateError("Checkpoint contents could not be validated.") from error
    except SQLAlchemyError as error:
        raise AgentWorkflowPersistenceError("Approval could not be recorded.") from error
    finally:
        database.rollback()


def _current_attempt(database: Session, run_id: str, attempt: int) -> ApprovalResumeJob | None:
    return database.scalar(
        select(ApprovalResumeJob)
        .where(
            ApprovalResumeJob.run_id == run_id,
            ApprovalResumeJob.state == "pending",
            ApprovalResumeJob.attempts == attempt,
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )


def reconcile_one(
    session_factory: Callable[[], Session], graph_store: PostgresAgentGraph, run_id: str
) -> None:
    from app.agent.graph import MODEL_INFERENCE_NODES

    with graph_store.claim(run_id) as graph:
        if graph is None:
            return
        with session_factory() as database:
            job = database.get(ApprovalResumeJob, run_id)
            if (
                job is None
                or job.state != "pending"
                or job.error_code == INFERENCE_REQUIRED
                or job.available_at > utc_now()
            ):
                return
            job = _current_attempt(database, run_id, job.attempts)
            if job is None:
                return
            attempt = job.attempts + 1
            job.attempts = attempt
            job.available_at = utc_now() + timedelta(seconds=min(60, 2 ** min(attempt, 5)))
            database.commit()
            try:
                run = database.get(AgentRun, run_id)
                if run is None or run.checkpoint_backend != "postgres" or run.thread_id != run_id:
                    raise AgentWorkflowStateError("Run checkpoint binding does not match the job.")
                approval, work_order, decision = _load_decision(database, job)
                snapshot = graph.get_state(_config(run_id))
                proposal = _checkpoint_proposal(snapshot, run_id)
                _verify_binding(work_order, approval, run_id, proposal)
                needs_inference = any(node in MODEL_INFERENCE_NODES for node in snapshot.next)
                if not needs_inference and (
                    snapshot.next or snapshot.values.get("status") != AgentRunStatus.COMPLETED
                ):
                    identifiers = _pending_interrupt(snapshot, run_id, proposal)
                    if identifiers != (job.checkpoint_id, job.interrupt_id):
                        raise AgentWorkflowStateError("Pending checkpoint changed since approval.")
                    if attempt > MAX_ATTEMPTS:
                        raise AgentWorkflowStateError("Reconciliation retry budget exhausted.")
                    interrupt_id = job.interrupt_id
                    database.rollback()
                    payload = WorkOrderApprovalResume(
                        run_id=run_id, thread_id=run_id, decision=decision
                    )
                    graph.invoke(
                        Command(resume={interrupt_id: payload.model_dump(mode="json")}),
                        config=_config(run_id),
                        durability="sync",
                        interrupt_before=MODEL_INFERENCE_NODES,
                    )
                    snapshot = graph.get_state(_config(run_id))
                    _verify_binding(
                        work_order, approval, run_id, _checkpoint_proposal(snapshot, run_id)
                    )
                    needs_inference = any(node in MODEL_INFERENCE_NODES for node in snapshot.next)
                if (
                    snapshot.interrupts
                    or not _descends_from_approval(graph, snapshot, run_id, job.checkpoint_id)
                    or WorkOrderApprovalDecisionOutput.model_validate(
                        snapshot.values.get("approval_decision")
                    )
                    != decision
                ):
                    raise AgentWorkflowStateError(
                        "Checkpoint does not contain the authoritative decision."
                    )
                job = _current_attempt(database, run_id, attempt)
                if job is None:
                    return
                if needs_inference:
                    job.error_code = INFERENCE_REQUIRED
                    database.commit()
                    logger.warning(
                        "Approval recovery is pending because model inference is required."
                    )
                    return
                if snapshot.next or snapshot.values.get("status") != AgentRunStatus.COMPLETED:
                    raise AgentWorkflowStateError("Checkpoint has not completed approval recovery.")
                completed_at = utc_now()
                run.status, run.completed_at = AgentRunStatus.COMPLETED, completed_at
                run.duration_ms = _duration_ms(_restore_utc_timestamp(run.started_at), completed_at)
                diagnosis = snapshot.values.get("diagnosis")
                if diagnosis is not None:
                    run.final_response = MaintenanceDiagnosis.model_validate(diagnosis).summary
                run.error_message = run.error_type = None
                job.state, job.error_code = "completed", None
                database.commit()
            except (AgentWorkflowStateError, ValidationError):
                database.rollback()
                job = _current_attempt(database, run_id, attempt)
                if job is not None:
                    job.state = "blocked"
                    job.error_code = (
                        "retries_exhausted" if attempt > MAX_ATTEMPTS else "checkpoint_mismatch"
                    )
                    database.commit()
            except Exception as error:
                database.rollback()
                job = _current_attempt(database, run_id, attempt)
                if job is not None:
                    job.error_code = "retryable_failure"
                    if attempt > MAX_ATTEMPTS:
                        job.state, job.error_code = "blocked", "retries_exhausted"
                    database.commit()
                logger.warning("Approval reconciliation deferred (%s)", type(error).__name__)


def due_approval_runs(session_factory: Callable[[], Session]) -> list[str]:
    with session_factory() as database:
        return list(
            database.scalars(
                select(ApprovalResumeJob.run_id)
                .where(
                    ApprovalResumeJob.state == "pending",
                    ApprovalResumeJob.available_at <= utc_now(),
                    ApprovalResumeJob.error_code.is_distinct_from(INFERENCE_REQUIRED),
                )
                .order_by(ApprovalResumeJob.available_at, ApprovalResumeJob.run_id)
                .limit(8)
            )
        )


def approval_schedule(session_factory: Callable[[], Session]) -> list[tuple[str, datetime]]:
    with session_factory() as database:
        return [
            (run_id, available_at)
            for run_id, available_at in database.execute(
                select(ApprovalResumeJob.run_id, ApprovalResumeJob.available_at)
                .where(
                    ApprovalResumeJob.state == "pending",
                    ApprovalResumeJob.error_code.is_distinct_from(INFERENCE_REQUIRED),
                )
                .order_by(ApprovalResumeJob.available_at, ApprovalResumeJob.run_id)
                .limit(8)
            )
        ]
