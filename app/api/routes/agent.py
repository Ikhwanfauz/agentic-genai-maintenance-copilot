from typing import Annotated, NoReturn

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Request,
    status,
)
from sqlalchemy.orm import Session

from app.api.auth import require_owned_run, require_principal, require_supervisor
from app.api.dependencies import get_agent_graph
from app.core.config import get_settings
from app.core.privacy import WORKFLOW_FAILURE, redact_text
from app.db.session import get_db
from app.models.principal import Principal
from app.schemas.agent_api import (
    AgentApprovalDecisionRequest,
    AgentInvestigationStartRequest,
    AgentRunResponse,
    ApprovalDecisionRequest,
    InvestigationRequest,
)
from app.services.agent_workflows import (
    decide_agent_run_approval,
    get_agent_run,
    start_agent_investigation,
)
from app.services.exceptions import (
    AgentRunApprovalStateError,
    AgentRunNotFoundError,
    AgentWorkflowExecutionError,
    AgentWorkflowPersistenceError,
    AgentWorkflowServiceError,
    AgentWorkflowStateError,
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
    model_name = (
        settings.azure_openai_deployment
        if settings.llm_provider == "azure_openai" and settings.azure_openai_deployment
        else settings.llm_model
    )

    try:
        result = start_agent_investigation(
            database_session,
            get_agent_graph(http_request),
            AgentInvestigationStartRequest.model_validate(request.model_dump()),
            owner_id=principal.id,
            model_provider=settings.llm_provider,
            model_name=model_name,
        )
        return _safe_response(result)
    except AgentWorkflowServiceError as error:
        _raise_http_error(error)


@router.get(
    "/runs/{run_id}",
    response_model=AgentRunResponse,
    summary="Get an agent run",
)
def read_agent_run(
    run_id: str,
    http_request: Request,
    principal: CurrentPrincipal,
    database_session: DatabaseSession,
) -> AgentRunResponse:
    require_owned_run(database_session, run_id, principal)
    try:
        result = get_agent_run(
            database_session,
            get_agent_graph(http_request),
            run_id,
        )
        return _safe_response(result)
    except AgentWorkflowServiceError as error:
        _raise_http_error(error)


@router.post(
    "/runs/{run_id}/approval",
    response_model=AgentRunResponse,
    summary="Apply a human approval decision",
)
def decide_run_approval(
    run_id: str,
    request: ApprovalDecisionRequest,
    http_request: Request,
    supervisor: ApprovalPrincipal,
    database_session: DatabaseSession,
) -> AgentRunResponse:
    require_owned_run(database_session, run_id, supervisor)
    try:
        result = decide_agent_run_approval(
            database_session,
            get_agent_graph(http_request),
            run_id,
            AgentApprovalDecisionRequest(
                **request.model_dump(exclude={"decision_reason"}),
                decision_reason=redact_text(request.decision_reason),
                decided_by=supervisor.id,
            ),
            actor_id=supervisor.id,
        )
        return _safe_response(result)
    except (
        AgentWorkflowServiceError,
        WorkOrderServiceError,
    ) as error:
        _raise_http_error(error)


def _safe_response(result: AgentRunResponse) -> AgentRunResponse:
    if result.error_message is not None:
        return result.model_copy(update={"error_message": WORKFLOW_FAILURE})
    return result
