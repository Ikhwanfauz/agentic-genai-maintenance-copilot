from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from typing import Annotated
from urllib.parse import urlsplit

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import ColumnElement

from app.core.config import get_settings
from app.db.session import get_db
from app.models.agent_log import AgentRun
from app.models.principal import Principal, PrincipalRole

bearer = HTTPBearer(auto_error=False)
router = APIRouter(prefix="/auth", tags=["auth"])
ALGORITHM = "EdDSA"
APPROVAL_MAX_AGE = 120


@dataclass(frozen=True)
class AccessToken:
    issuer: str
    subject: str
    issued_at: int
    purpose: str
    run_id: str | None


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
    ):
        raise _unauthenticated()
    return AccessToken(issuer, subject, issued_at, purpose, run_id)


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


def require_principal(token: VerifiedToken, database: AuthDatabase, request: Request) -> Principal:
    if token.purpose != "api":
        raise _unauthenticated()
    principal = _active_principal(database, token)
    expected_role = request.headers.get("X-Workspace-Expected-Role")
    if expected_role is not None and expected_role != principal.role:
        raise HTTPException(
            409, "Workspace access changed.", headers={"X-Workspace-Context-Changed": "1"}
        )
    return principal


class PrincipalCapabilities(BaseModel):
    role: PrincipalRole
    can_start_investigation: bool


@router.get("/me", summary="Get the current workspace role and capabilities")
def read_identity(
    principal: Annotated[Principal, Depends(require_principal)],
) -> PrincipalCapabilities:
    return PrincipalCapabilities(role=PrincipalRole(principal.role), can_start_investigation=True)


def verify_approval_token(run_id: str, token: VerifiedToken) -> AccessToken:
    age = int(datetime.now(UTC).timestamp()) - token.issued_at
    if token.purpose != "approval" or token.run_id != run_id or not 0 <= age < APPROVAL_MAX_AGE:
        raise HTTPException(403, "Recent TOTP verification is required for this approval.")
    return token


def require_supervisor(
    token: Annotated[AccessToken, Depends(verify_approval_token)], database: AuthDatabase
) -> Principal:
    principal = _active_principal(database, token)
    if principal.role != PrincipalRole.SUPERVISOR:
        raise HTTPException(403, "Supervisor access required.")
    return principal


def visible_run_conditions(principal: Principal) -> tuple[ColumnElement[bool], ...]:
    cutoff = datetime.now(UTC) - timedelta(days=get_settings().investigation_retention_days)
    conditions = (AgentRun.owner_id.is_not(None), AgentRun.started_at >= cutoff)
    if principal.role == PrincipalRole.OPERATOR:
        return (*conditions, AgentRun.owner_id == principal.id)
    return conditions


def require_owned_run(database: Session, run_id: str, principal: Principal) -> str:
    statement = select(AgentRun.owner_id).where(
        AgentRun.id == run_id, *visible_run_conditions(principal)
    )
    owner_id = database.scalar(statement)
    if owner_id is None:
        raise HTTPException(404, "Investigation not found.")
    return owner_id
