import base64
import json
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import String, and_, cast, or_, select
from sqlalchemy.orm import Session

from app.api.auth import visible_run_conditions
from app.models.agent_log import AgentRun
from app.models.enums import AgentRunStatus
from app.models.principal import Principal, RecruiterDemoSession
from app.schemas.agent_api import RunHistoryItem, RunHistoryPage

MAX_CURSOR_LENGTH = 256
KNOWN_RUN_STATUSES = frozenset(status.value for status in AgentRunStatus)


def _utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def _encode_cursor(started_at: datetime, run_id: str) -> str:
    payload = json.dumps(
        [1, _utc(started_at).isoformat(timespec="microseconds"), run_id], separators=(",", ":")
    )
    return base64.urlsafe_b64encode(payload.encode()).decode().rstrip("=")


def decode_history_cursor(cursor: str) -> tuple[datetime, str]:
    try:
        if not 1 <= len(cursor) <= MAX_CURSOR_LENGTH:
            raise ValueError
        version, timestamp, run_id = json.loads(
            base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4))
        )
        if version != 1 or not isinstance(timestamp, str) or not isinstance(run_id, str):
            raise ValueError
        started_at = datetime.fromisoformat(timestamp)
        if str(UUID(run_id)) != run_id or _encode_cursor(started_at, run_id) != cursor:
            raise ValueError
    except (OverflowError, TypeError, ValueError):
        raise ValueError("Invalid history cursor.") from None
    return started_at, run_id


def list_recent_runs(
    database: Session,
    principal: Principal,
    limit: int,
    after: tuple[datetime, str] | None,
    demo: RecruiterDemoSession | None = None,
) -> RunHistoryPage:
    statement = select(
        AgentRun.id, cast(AgentRun.status, String), AgentRun.started_at, AgentRun.completed_at
    ).where(*visible_run_conditions(principal, demo), AgentRun.checkpoint_backend == "postgres")
    if after is not None:
        started_at, run_id = after
        statement = statement.where(
            or_(
                AgentRun.started_at < started_at,
                and_(AgentRun.started_at == started_at, AgentRun.id < run_id),
            )
        )
    rows = database.execute(
        statement.order_by(AgentRun.started_at.desc(), AgentRun.id.desc()).limit(limit + 1)
    ).all()
    items = [
        RunHistoryItem(
            run_id=run_id,
            status=AgentRunStatus(raw_status) if raw_status in KNOWN_RUN_STATUSES else "unknown",
            started_at=_utc(started_at),
            completed_at=_utc(completed_at) if completed_at is not None else None,
        )
        for run_id, raw_status, started_at, completed_at in rows[:limit]
    ]
    next_cursor = (
        _encode_cursor(items[-1].started_at, items[-1].run_id) if len(rows) > limit else None
    )
    return RunHistoryPage(items=items, next_cursor=next_cursor)
