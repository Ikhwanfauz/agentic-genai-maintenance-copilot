from typing import Annotated, NoReturn

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    Request,
    Response,
    status,
)
from sqlalchemy.orm import Session

from app.api.auth import (
    RECRUITER_ASSET,
    RECRUITER_QUESTION,
    admit_recruiter_run,
    require_owned_run,
    require_principal,
    require_supervisor,
    selected_demo,
)
from app.api.dependencies import get_agent_graph
from app.api.run_history import MAX_CURSOR_LENGTH, decode_history_cursor, list_recent_runs
from app.api.run_usage import read_run_usage
from app.core.config import get_settings
from app.core.privacy import (
    INTERRUPTED_BEFORE_CHECKPOINT,
    INTERRUPTED_START,
    WORKFLOW_FAILURE,
    redact_text,
)
from app.db.session import get_db
from app.models.principal import Principal, PrincipalRole
from app.schemas.agent_api import (
    AgentApprovalDecisionRequest,
    AgentInvestigationStartRequest,
    AgentRunDetailWithUsage,
    AgentRunResponse,
    ApprovalDecisionRequest,
    ApprovalReceipt,
    ApprovalReceiptWithUsage,
    InvestigationRequest,
    RunHistoryPage,
    UnavailableApproval,
)
from app.schemas.model_usage import COUNTER_VERSION
from app.services.agent_workflows import (
    decide_agent_run_approval,
    get_agent_run,
    start_agent_investigation,
)
from app.services.durable_approvals import (
    approval_receipt,
    queue_approval,
    read_approval_availability,
)
from app.services.exceptions import (
    AgentRunApprovalStateError,
    AgentRunNotFoundError,
    AgentWorkflowExecutionError,
    AgentWorkflowPersistenceError,
    AgentWorkflowServiceError,
    AgentWorkflowStateError,
    ApprovalAuthorizationError,
    WorkOrderPersistenceError,
    WorkOrderServiceError,
)

router = APIRouter(
    prefix="/agent",
    tags=["agent"],
)

DatabaseSession = Annotated[
    Session,
    Depends(get_db),
]
CurrentPrincipal = Annotated[Principal, Depends(require_principal)]
ApprovalPrincipal = Annotated[Principal, Depends(require_supervisor)]


def _raise_http_error(
    error: Exception,
) -> NoReturn:
    if isinstance(error, ApprovalAuthorizationError):
        raise HTTPException(403, "Supervisor access required.") from error

    if isinstance(error, AgentRunNotFoundError):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Investigation not found.",
        ) from error

    if isinstance(
        error,
        (
            AgentWorkflowPersistenceError,
            WorkOrderPersistenceError,
        ),
    ):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The workflow persistence service is unavailable.",
        ) from error

    if isinstance(
        error,
        (
            AgentRunApprovalStateError,
            AgentWorkflowStateError,
            WorkOrderServiceError,
        ),
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The operation conflicts with the current workflow state.",
        ) from error

    if isinstance(
        error,
        (
            AgentWorkflowExecutionError,
            AgentWorkflowServiceError,
        ),
    ):
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="The agent workflow could not be completed.",
        ) from error

    raise HTTPException(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail="An unexpected agent workflow error occurred.",
    ) from error


@router.post(
    "/investigations",
    response_model=AgentRunResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Start a maintenance investigation",
)
def start_investigation(
    request: InvestigationRequest,
    http_request: Request,
    principal: CurrentPrincipal,
    database_session: DatabaseSession,
) -> AgentRunResponse:
    settings = get_settings()
    limits = getattr(http_request.app.state, "recruiter_run_limits", None)
    if principal.recruiter_demo and limits is None:
        raise HTTPException(403, "Recruiter investigations are unavailable in this environment.")
    if limits is not None and (
        request.asset_code != RECRUITER_ASSET or request.user_query != RECRUITER_QUESTION
    ):
        raise HTTPException(422, "Use the scripted P-101 inspection question and asset code.")
    if limits is not None:
        request = request.model_copy(update={"max_iterations": 6})
    model_name = (
        settings.azure_openai_deployment
        if settings.llm_provider == "azure_openai" and settings.azure_openai_deployment
        else settings.llm_model
    )

    try:
        graph = get_agent_graph(http_request)
        demo_session_id = (
            admit_recruiter_run(database_session, principal, http_request, limits)
            if principal.recruiter_demo
            else None
        )
        result = start_agent_investigation(
            database_session,
            graph,
            AgentInvestigationStartRequest.model_validate(request.model_dump()),
            owner_id=principal.id,
            demo_session_id=demo_session_id,
            checkpoint_backend="postgres"
            if settings.langgraph_checkpoint_backend == "postgres"
            else None,
            model_provider=settings.llm_provider if limits is None else None,
            model_name=model_name if limits is None else None,
            usage_accounting_version=COUNTER_VERSION if limits is None else None,
            lock_start=limits is not None,
        )
        return _safe_response(result)
    except AgentWorkflowServiceError as error:
        _raise_http_error(error)


@router.get("/runs", summary="List recent authorized PostgreSQL investigation runs")
def read_recent_runs(
    request: Request,
    principal: CurrentPrincipal,
    database_session: DatabaseSession,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    cursor: Annotated[str | None, Query(max_length=MAX_CURSOR_LENGTH)] = None,
) -> RunHistoryPage:
    names = [name for name, _ in request.query_params.multi_items()]
    if len(names) != len(set(names)) or set(names) - {"limit", "cursor"}:
        raise HTTPException(422, "Invalid request.")
    try:
        after = decode_history_cursor(cursor) if cursor is not None else None
    except ValueError:
        raise HTTPException(422, "Invalid request.") from None
    return list_recent_runs(database_session, principal, limit, after, selected_demo(request))


@router.get(
    "/runs/{run_id}",
    response_model=AgentRunDetailWithUsage
    | ApprovalReceiptWithUsage
    | AgentRunResponse
    | ApprovalReceipt,
    summary="Get an agent run",
)
def read_agent_run(
    run_id: str,
    http_request: Request,
    principal: CurrentPrincipal,
    database_session: DatabaseSession,
) -> AgentRunResponse | ApprovalReceipt:
    owner_id = require_owned_run(database_session, run_id, principal, selected_demo(http_request))
    result = _read_run_detail(run_id, http_request, principal, database_session)
    if principal.recruiter_demo or owner_id != principal.id:
        return result

    usage = read_run_usage(database_session, run_id, principal)
    if isinstance(result, ApprovalReceipt):
        return ApprovalReceiptWithUsage(**result.model_dump(), usage=usage)
    return AgentRunDetailWithUsage(**result.model_dump(), usage=usage)


def _read_run_detail(
    run_id: str, http_request: Request, principal: Principal, database_session: Session
) -> AgentRunResponse | ApprovalReceipt:
    try:
        durable = get_settings().langgraph_checkpoint_backend == "postgres"
        receipt = approval_receipt(database_session, run_id) if durable else None
        if receipt is not None and receipt.approval_sync != "completed":
            if receipt.approval_sync == "pending":
                _wake_reconciliation(http_request)
            return receipt
        graph = get_agent_graph(http_request)
        result = get_agent_run(
            database_session,
            graph,
            run_id,
            checkpoint_backend="postgres" if durable else None,
        )
        if receipt is not None:
            return _safe_response(
                result.model_copy(
                    update={
                        "approval_sync": "completed",
                        "approval_availability": UnavailableApproval(state="already_decided"),
                    }
                )
            )
        availability = (
            read_approval_availability(database_session, graph, result)
            if durable and principal.role == PrincipalRole.SUPERVISOR and principal.active
            else UnavailableApproval(state="unavailable")
        )
        return _safe_response(result.model_copy(update={"approval_availability": availability}))
    except AgentWorkflowServiceError as error:
        _raise_http_error(error)


@router.post(
    "/runs/{run_id}/approval",
    response_model=AgentRunResponse | ApprovalReceipt,
    responses={
        202: {"model": ApprovalReceipt},
        409: {"description": "Conflicting or blocked approval"},
    },
    summary="Apply a human approval decision",
)
def decide_run_approval(
    run_id: str,
    request: ApprovalDecisionRequest,
    http_request: Request,
    response: Response,
    supervisor: ApprovalPrincipal,
    database_session: DatabaseSession,
) -> AgentRunResponse | ApprovalReceipt:
    require_owned_run(database_session, run_id, supervisor)
    decision = AgentApprovalDecisionRequest(
        **request.model_dump(exclude={"decision_reason"}),
        decision_reason=redact_text(request.decision_reason),
        decided_by=supervisor.id,
    )
    try:
        if get_settings().langgraph_checkpoint_backend == "postgres":
            try:
                receipt = queue_approval(
                    database_session, lambda: get_agent_graph(http_request), run_id, decision
                )
            finally:
                _wake_reconciliation(http_request)
            response.status_code = {"pending": 202, "completed": 200, "blocked": 409}[
                receipt.approval_sync
            ]
            return receipt
        result = decide_agent_run_approval(
            database_session,
            get_agent_graph(http_request),
            run_id,
            decision,
            actor_id=supervisor.id,
        )
        return _safe_response(result)
    except (
        AgentWorkflowServiceError,
        WorkOrderServiceError,
    ) as error:
        _raise_http_error(error)


def _safe_response(result: AgentRunResponse) -> AgentRunResponse:
    if result.error_message not in (None, INTERRUPTED_BEFORE_CHECKPOINT, INTERRUPTED_START):
        return result.model_copy(update={"error_message": WORKFLOW_FAILURE})
    return result


def _wake_reconciliation(request: Request) -> None:
    notify = getattr(request.app.state, "wake_reconciliation", None)
    if notify is not None:
        notify()
