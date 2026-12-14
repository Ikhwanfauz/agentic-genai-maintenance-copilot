import logging
from asyncio import Event, create_task, get_running_loop, wait_for
from collections.abc import (
    AsyncIterator,
    Callable,
)
from contextlib import (
    AbstractContextManager,
    asynccontextmanager,
)
from threading import Lock
from typing import TYPE_CHECKING

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from app.agent.postgres_checkpoint import PostgresAgentGraph
from app.api.auth import RecruiterRunLimits
from app.api.auth import router as auth_router
from app.api.dependencies import get_application_graph
from app.api.maintenance_lookup import router as maintenance_lookup_router
from app.api.routes.agent import router as agent_router
from app.api.routes.health import router as health_router
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.db.session import SessionLocal
from app.services.agent_workflows import utc_now
from app.services.durable_approvals import approval_schedule, due_approval_runs, reconcile_one

if TYPE_CHECKING:
    from app.agent.runtime import AgentRuntime

settings = get_settings()
configure_logging(settings)

logger = logging.getLogger(__name__)

AgentRuntimeFactory = Callable[
    [],
    AbstractContextManager["AgentRuntime"],
]


def create_default_agent_runtime() -> AbstractContextManager["AgentRuntime"]:
    from app.agent.runtime import open_agent_runtime

    return open_agent_runtime(settings)


def create_offline_agent_runtime() -> AbstractContextManager["AgentRuntime"]:
    from app.agent.runtime import open_recruiter_runtime

    return open_recruiter_runtime(settings)


async def reconcile_approvals(application: FastAPI, stopping: Event) -> None:
    while not stopping.is_set():
        try:
            runs = await run_in_threadpool(due_approval_runs, SessionLocal)
            if runs and not stopping.is_set():
                graph = await run_in_threadpool(get_application_graph, application)
                if not isinstance(graph, PostgresAgentGraph):
                    raise RuntimeError("Approval worker requires the PostgreSQL graph.")
                for run_id in runs:
                    if stopping.is_set():
                        break
                    await run_in_threadpool(reconcile_one, SessionLocal, graph, run_id)
        except Exception as error:
            logger.warning("Approval worker pass deferred (%s)", type(error).__name__)
        try:
            await wait_for(stopping.wait(), timeout=2)
        except TimeoutError:
            pass


async def reconcile_offline_approvals(application: FastAPI, stopping: Event, wake: Event) -> None:
    while not stopping.is_set():
        # Clear before the SQL read so a concurrent commit cannot lose its signal.
        wake.clear()
        try:
            schedule = await run_in_threadpool(approval_schedule, SessionLocal)
            now = utc_now()
            due = [run_id for run_id, available in schedule if available <= now]
            if due and not stopping.is_set():
                graph = await run_in_threadpool(get_application_graph, application)
                if not isinstance(graph, PostgresAgentGraph):
                    raise RuntimeError("Approval worker requires the PostgreSQL graph.")
                for run_id in due:
                    if stopping.is_set():
                        break
                    await run_in_threadpool(reconcile_one, SessionLocal, graph, run_id)
                delay = 1.0
            else:
                delay = (schedule[0][1] - now).total_seconds() if schedule else None
        except Exception as error:
            logger.warning("Approval worker pass deferred (%s)", type(error).__name__)
            delay = 30.0
        if not stopping.is_set():
            try:
                await wait_for(wake.wait(), timeout=delay)
            except TimeoutError:
                pass


@asynccontextmanager
async def lifespan(
    application: FastAPI,
) -> AsyncIterator[None]:
    logger.info("Application starting")
    stopping = Event()
    wake = Event()
    if application.state.recruiter_run_limits is not None:
        from app.services.offline_recovery import recover_offline_starts

        def graph_factory() -> PostgresAgentGraph:
            graph = get_application_graph(application)
            if not isinstance(graph, PostgresAgentGraph):
                raise RuntimeError("Offline recovery requires PostgreSQL checkpoints.")
            return graph

        await run_in_threadpool(
            recover_offline_starts, SessionLocal, settings.database_url, graph_factory
        )
        loop = get_running_loop()
        application.state.wake_reconciliation = lambda: loop.call_soon_threadsafe(wake.set)
        worker = create_task(reconcile_offline_approvals(application, stopping, wake))
    elif get_settings().langgraph_checkpoint_backend == "postgres":
        worker = create_task(reconcile_approvals(application, stopping))
    else:
        worker = None

    try:
        yield
    finally:
        if worker is not None:
            stopping.set()
            wake.set()
            await worker
        runtime_context = getattr(
            application.state,
            "agent_runtime_context",
            None,
        )

        if runtime_context is not None:
            runtime_context.__exit__(
                None,
                None,
                None,
            )
            application.state.agent_runtime_context = None
            application.state.agent_graph = None

        logger.info("Application shutting down")


def create_app(
    *,
    runtime_factory: AgentRuntimeFactory | None = None,
    recruiter_run_limits: RecruiterRunLimits | None = None,
) -> FastAPI:
    if recruiter_run_limits is not None and (
        runtime_factory is not None
        or settings.app_env != "test"
        or settings.langgraph_checkpoint_backend != "postgres"
        or any(
            (
                settings.openai_api_key,
                settings.groq_api_key,
                settings.azure_openai_api_key,
                settings.azure_openai_endpoint,
            )
        )
    ):
        raise ValueError("Recruiter starts require an isolated offline PostgreSQL test runtime.")
    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        lifespan=lifespan,
    )
    application.state.agent_graph = None
    application.state.agent_runtime_context = None
    application.state.recruiter_run_limits = recruiter_run_limits
    application.state.agent_runtime_factory = (
        create_offline_agent_runtime
        if recruiter_run_limits is not None
        else runtime_factory or create_default_agent_runtime
    )
    application.state.agent_runtime_lock = Lock()

    @application.exception_handler(RequestValidationError)
    async def invalid_request(_request: Request, _error: RequestValidationError) -> JSONResponse:
        return JSONResponse({"detail": "Invalid request."}, status_code=422)

    @application.middleware("http")
    async def safe_http_boundary(request: Request, call_next):
        try:
            response = await call_next(request)
        except Exception as error:
            logger.error("Unhandled application error (%s)", type(error).__name__)
            response = JSONResponse(
                {"detail": "The request could not be completed."}, status_code=500
            )
        if request.url.path.startswith(("/agent/", "/assets/", "/auth/")):
            response.headers["Cache-Control"] = "no-store"
        return response

    application.include_router(health_router)
    application.include_router(auth_router)
    application.include_router(agent_router)
    application.include_router(maintenance_lookup_router)

    return application


app = create_app()
