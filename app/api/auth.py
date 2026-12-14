from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from re import fullmatch
from typing import Annotated, Literal
from urllib.parse import urlsplit

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, or_, select, text
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import ColumnElement

from app.core.config import get_settings
from app.core.privacy import REFUNDED_START
from app.db.session import get_db
from app.models.agent_log import AgentRun
from app.models.enums import AgentRunStatus
from app.models.principal import Principal, PrincipalRole, RecruiterDemoSession

bearer = HTTPBearer(auto_error=False)
router = APIRouter(prefix="/auth", tags=["auth"])
ALGORITHM = "EdDSA"
APPROVAL_MAX_AGE = 120
RECRUITER_ASSET = "P-101"
RECRUITER_QUESTION = "Investigate the P-101 vibration trend and propose a safe inspection."


class RecruiterRunLimits(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True)

    per_session: int = Field(gt=0)
    per_utc_day: int = Field(gt=0)


@dataclass(frozen=True)
class AccessToken:
    issuer: str
    subject: str
    issued_at: int
    purpose: str
    run_id: str | None
    session_id: str | None = None
    demo_revision: int | None = None


def _unauthenticated() -> HTTPException:
    return HTTPException(401, "Authentication required.", headers={"WWW-Authenticate": "Bearer"})


@lru_cache(maxsize=4)
def _jwks_client(url: str) -> jwt.PyJWKClient:
    return jwt.PyJWKClient(url, timeout=2, lifespan=60)


def _trusted_endpoint(url: str) -> bool:
    parts = urlsplit(url)
    return bool(
        parts.hostname
        and not parts.username
        and not parts.password
        and (
            parts.scheme == "https"
            or (parts.scheme == "http" and parts.hostname in {"localhost", "127.0.0.1", "::1"})
        )
    )


def verify_api_token(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> AccessToken:
    if credentials is None or len(credentials.credentials) > 4096:
        raise _unauthenticated()
    settings = get_settings()
    issuer, jwks_url = settings.auth_issuer, settings.auth_jwks_url
    if (
        not issuer
        or not jwks_url
        or not _trusted_endpoint(issuer)
        or not _trusted_endpoint(jwks_url)
    ):
        raise HTTPException(503, "Authentication is temporarily unavailable.")
    try:
        header = jwt.get_unverified_header(credentials.credentials)
        key_id = header.get("kid")
        if header.get("alg") != ALGORITHM or not isinstance(key_id, str) or not key_id:
            raise _unauthenticated()
        # A token-controlled key ID must never trigger an extra outbound request.
        keys = _jwks_client(jwks_url).get_signing_keys()
        key = next((key for key in keys if key.key_id == key_id), None)
        if key is None or key.algorithm_name != ALGORITHM:
            raise _unauthenticated()
        claims = jwt.decode(
            credentials.credentials,
            key.key,
            algorithms=[ALGORITHM],
            issuer=issuer,
            audience=settings.auth_audience,
            options={"require": ["iss", "aud", "sub", "iat", "exp"], "strict_aud": True},
        )
    except jwt.PyJWKClientConnectionError:
        raise HTTPException(503, "Authentication is temporarily unavailable.") from None
    except (jwt.PyJWTError, ValueError, TypeError):
        raise _unauthenticated() from None
    subject, issued_at, expires_at = claims["sub"], claims["iat"], claims["exp"]
    purpose = claims.get("purpose")
    run_id = claims.get("run_id")
    session_id = claims.get("sid")
    demo_revision = claims.get("demo_revision")
    if (
        not isinstance(subject, str)
        or not subject
        or len(subject) > 255
        or type(issued_at) is not int
        or type(expires_at) is not int
        or not 0 < expires_at - issued_at <= settings.auth_token_max_seconds
        or purpose not in ("api", "approval")
        or (
            purpose == "approval"
            and (
                not isinstance(run_id, str)
                or not run_id
                or len(run_id) > 100
                or expires_at - issued_at > APPROVAL_MAX_AGE
            )
        )
        or (purpose == "api" and run_id is not None)
        or (
            session_id is not None
            and (
                not isinstance(session_id, str)
                or not fullmatch(r"[A-Za-z0-9_-]{1,128}", session_id)
            )
        )
        or (
            demo_revision is not None
            and (type(demo_revision) is not int or not 0 < demo_revision <= 2**31 - 1)
        )
        or (purpose == "approval" and (session_id is not None or demo_revision is not None))
    ):
        raise _unauthenticated()
    return AccessToken(issuer, subject, issued_at, purpose, run_id, session_id, demo_revision)


VerifiedToken = Annotated[AccessToken, Depends(verify_api_token)]
AuthDatabase = Annotated[Session, Depends(get_db)]


def _active_principal(database: Session, token: AccessToken) -> Principal:
    principal = database.scalar(
        select(Principal).where(
            Principal.issuer == token.issuer,
            Principal.subject == token.subject,
            Principal.active.is_(True),
        )
    )
    if principal is None or principal.role not in (
        PrincipalRole.OPERATOR,
        PrincipalRole.SUPERVISOR,
    ):
        raise HTTPException(403, "Account access denied.")
    return principal


def _demo_session_id(
    database: Session, principal: Principal, token: AccessToken, *, lock: bool = False
) -> str:
    if not token.session_id or principal.role != PrincipalRole.OPERATOR:
        raise _unauthenticated()
    now = datetime.now(UTC)
    live = database.scalar(
        text(
            """SELECT 1 FROM better_auth.session
            WHERE id = :session AND "userId" = :subject AND "expiresAt" > :now
              AND "createdAt" > :cutoff"""
            + (" FOR SHARE" if lock else "")
        ),
        {
            "session": token.session_id,
            "subject": principal.subject,
            "now": now,
            "cutoff": now - timedelta(minutes=30),
        },
    )
    if live != 1:
        raise _unauthenticated()
    return token.session_id


def _workspace_changed() -> HTTPException:
    return HTTPException(
        409, "Workspace access changed.", headers={"X-Workspace-Context-Changed": "1"}
    )


def require_principal(token: VerifiedToken, database: AuthDatabase, request: Request) -> Principal:
    if token.purpose != "api":
        raise _unauthenticated()
    principal = _active_principal(database, token)
    expected_role = request.headers.get("X-Workspace-Expected-Role")
    if expected_role is not None and expected_role != principal.role:
        raise _workspace_changed()
    if principal.recruiter_demo:
        session_id = _demo_session_id(database, principal, token)
        demo = database.get(RecruiterDemoSession, session_id)
        if demo is not None and demo.principal_id != principal.id:
            raise _unauthenticated()
        if request.url.path not in ("/auth/me", "/auth/demo-experience"):
            if not request.url.path.startswith("/agent/"):
                raise HTTPException(403, "This route is unavailable in the recruiter demo.")
            if demo is None or token.demo_revision != demo.revision:
                raise _workspace_changed()
        request.state.recruiter_demo = demo
        request.state.recruiter_token = token
    return principal


DemoMode = Literal["operator", "supervisor_preview"]


class DemoExperience(BaseModel):
    mode: DemoMode | Literal["unselected"]
    revision: int


class DemoSelection(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    mode: DemoMode
    revision: int = Field(ge=0, lt=2**31 - 1)


class PrincipalCapabilities(BaseModel):
    role: PrincipalRole
    can_start_investigation: bool
    recruiter_demo: DemoExperience | None = None


def selected_demo(request: Request) -> RecruiterDemoSession | None:
    return getattr(request.state, "recruiter_demo", None)


def admit_recruiter_run(
    database: Session, principal: Principal, request: Request, limits: RecruiterRunLimits
) -> str:
    token: AccessToken | None = getattr(request.state, "recruiter_token", None)
    if token is None:
        raise _unauthenticated()
    # Mode selection takes the same lock. The new run commits before graph execution,
    # so a concurrent caller sees the occupied slot even if the first response is lost.
    locked = database.get(Principal, principal.id, with_for_update=True, populate_existing=True)
    if locked is None or not locked.active or not locked.recruiter_demo:
        raise _unauthenticated()
    session_id = _demo_session_id(database, locked, token, lock=True)
    demo = database.get(RecruiterDemoSession, session_id, populate_existing=True)
    if demo is None or demo.principal_id != locked.id or demo.revision != token.demo_revision:
        raise _workspace_changed()
    if demo.mode != "operator":
        raise HTTPException(403, "Only Operator Demo can start an investigation.")

    in_session = AgentRun.demo_session_id == session_id
    midnight = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    daily_count, session_count, active_count = database.execute(
        select(
            func.count().filter(AgentRun.started_at >= midnight),
            func.count().filter(in_session),
            func.count().filter(in_session, AgentRun.status == AgentRunStatus.RUNNING),
        ).where(
            AgentRun.owner_id == locked.id,
            AgentRun.demo_session_id.is_not(None),
            or_(
                AgentRun.status != AgentRunStatus.FAILED,
                AgentRun.error_type.is_distinct_from(REFUNDED_START),
                AgentRun.completed_at.is_(None),
            ),
        )
    ).one()
    if session_count >= limits.per_session or daily_count >= limits.per_utc_day or active_count:
        raise HTTPException(429, "Recruiter investigation limit reached.")
    return session_id


@router.get(
    "/me",
    summary="Get the current workspace role and capabilities",
    response_model_exclude_none=True,
)
def read_identity(
    request: Request,
    principal: Annotated[Principal, Depends(require_principal)],
) -> PrincipalCapabilities:
    if principal.recruiter_demo:
        demo = selected_demo(request)
        return PrincipalCapabilities(
            role=PrincipalRole.OPERATOR,
            can_start_investigation=(
                demo is not None
                and demo.mode == "operator"
                and getattr(request.app.state, "recruiter_run_limits", None) is not None
            ),
            recruiter_demo=DemoExperience(
                mode=demo.mode if demo else "unselected", revision=demo.revision if demo else 0
            ),
        )
    return PrincipalCapabilities(role=PrincipalRole(principal.role), can_start_investigation=True)


@router.post("/demo-experience", summary="Select a recruiter experience for this session")
def select_demo_experience(
    selection: DemoSelection,
    principal: Annotated[Principal, Depends(require_principal)],
    token: VerifiedToken,
    database: AuthDatabase,
) -> DemoExperience:
    if not principal.recruiter_demo:
        raise HTTPException(403, "Recruiter access required.")
    # Serialize initial selection and switches, including requests before a session row exists.
    locked = database.get(Principal, principal.id, with_for_update=True, populate_existing=True)
    if locked is None or not locked.active or not locked.recruiter_demo:
        raise HTTPException(403, "Recruiter access required.")
    session_id = _demo_session_id(database, locked, token)
    demo = database.get(RecruiterDemoSession, session_id, populate_existing=True)
    revision = demo.revision if demo else 0
    if (demo is not None and demo.principal_id != principal.id) or selection.revision != revision:
        raise _workspace_changed()
    if demo is None:
        database.add(
            RecruiterDemoSession(
                session_id=session_id, principal_id=principal.id, mode=selection.mode, revision=1
            )
        )
    else:
        demo.mode = selection.mode
        demo.revision = revision + 1
    database.commit()
    return DemoExperience(mode=selection.mode, revision=revision + 1)


def verify_approval_token(run_id: str, token: VerifiedToken) -> AccessToken:
    age = int(datetime.now(UTC).timestamp()) - token.issued_at
    if token.purpose != "approval" or token.run_id != run_id or not 0 <= age < APPROVAL_MAX_AGE:
        raise HTTPException(403, "Recent TOTP verification is required for this approval.")
    return token


def require_supervisor(
    token: Annotated[AccessToken, Depends(verify_approval_token)], database: AuthDatabase
) -> Principal:
    principal = _active_principal(database, token)
    if principal.recruiter_demo or principal.role != PrincipalRole.SUPERVISOR:
        raise HTTPException(403, "Supervisor access required.")
    return principal


def visible_run_conditions(
    principal: Principal, demo: RecruiterDemoSession | None = None
) -> tuple[ColumnElement[bool], ...]:
    cutoff = datetime.now(UTC) - timedelta(days=get_settings().investigation_retention_days)
    conditions = (AgentRun.owner_id.is_not(None), AgentRun.started_at >= cutoff)
    if principal.recruiter_demo:
        if demo is None or demo.principal_id != principal.id:
            raise _unauthenticated()
        return (
            *conditions,
            AgentRun.owner_id == principal.id,
            AgentRun.demo_session_id == demo.session_id,
        )
    conditions = (*conditions, AgentRun.demo_session_id.is_(None))
    if principal.role == PrincipalRole.OPERATOR:
        return (*conditions, AgentRun.owner_id == principal.id)
    return conditions


def require_owned_run(
    database: Session, run_id: str, principal: Principal, demo: RecruiterDemoSession | None = None
) -> str:
    statement = select(AgentRun.owner_id).where(
        AgentRun.id == run_id, *visible_run_conditions(principal, demo)
    )
    owner_id = database.scalar(statement)
    if owner_id is None:
        raise HTTPException(404, "Investigation not found.")
    return owner_id
