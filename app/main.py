import logging
from collections.abc import (
    AsyncIterator,
    Callable,
)
from contextlib import (
    AbstractContextManager,
    asynccontextmanager,
)
from threading import Lock

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.agent.runtime import (
    AgentRuntime,
    open_agent_runtime,
)
from app.api.maintenance_lookup import router as maintenance_lookup_router
from app.api.routes.agent import router as agent_router
from app.api.routes.health import router as health_router
from app.core.config import get_settings
from app.core.logging import configure_logging

settings = get_settings()
configure_logging(settings)

logger = logging.getLogger(__name__)

AgentRuntimeFactory = Callable[
    [],
    AbstractContextManager[AgentRuntime],
]


def create_default_agent_runtime() -> AbstractContextManager[AgentRuntime]:
    return open_agent_runtime(settings)


@asynccontextmanager
async def lifespan(
    application: FastAPI,
) -> AsyncIterator[None]:
    logger.info("Application starting")

    try:
        yield
    finally:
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
) -> FastAPI:
    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        lifespan=lifespan,
    )
    application.state.agent_graph = None
    application.state.agent_runtime_context = None
    application.state.agent_runtime_factory = runtime_factory or create_default_agent_runtime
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
        if request.url.path.startswith(("/agent/", "/assets/")):
            response.headers["Cache-Control"] = "no-store"
        return response

    application.include_router(health_router)
    application.include_router(agent_router)
    application.include_router(maintenance_lookup_router)

    return application


app = create_app()
