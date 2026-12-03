import os
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import get_settings
from app.db.session import postgres_schema_is_ready

router = APIRouter(tags=["system"])


class HealthResponse(BaseModel):
    status: Literal["healthy"]
    service: str
    version: str


class ReadinessResponse(BaseModel):
    status: Literal["ready"]


def checkpoint_storage_is_ready(checkpoint_path: str) -> bool:
    if not checkpoint_path.strip() or checkpoint_path == ":memory:":
        return False

    path = Path(checkpoint_path)
    if not path.parent.is_dir() or not os.access(path.parent, os.W_OK | os.X_OK):
        return False
    return not path.exists() or (path.is_file() and os.access(path, os.R_OK | os.W_OK))


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Check application health",
)
def health_check() -> HealthResponse:
    settings = get_settings()

    return HealthResponse(
        status="healthy",
        service=settings.app_name,
        version=settings.app_version,
    )


@router.get("/ready", response_model=ReadinessResponse, summary="Check deployment readiness")
def readiness_check() -> ReadinessResponse:
    try:
        is_ready = (
            checkpoint_storage_is_ready(get_settings().langgraph_checkpoint_path)
            and postgres_schema_is_ready()
        )
    except (OSError, SQLAlchemyError):
        is_ready = False
    if not is_ready:
        raise HTTPException(
            status_code=503, detail="Required application dependencies are unavailable."
        )
    return ReadinessResponse(status="ready")
