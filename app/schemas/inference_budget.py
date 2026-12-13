import json
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from hashlib import sha256
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, IPvAnyAddress

Amount = Annotated[Decimal, Field(ge=0, max_digits=24, decimal_places=12)]
PositiveAmount = Annotated[Decimal, Field(gt=0, max_digits=24, decimal_places=12)]
Reference = Annotated[str, Field(min_length=1, max_length=100, pattern=r"^[A-Za-z0-9_.:-]+$")]
Identifier = Annotated[str, Field(pattern=r"^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$")]
Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
CANARY_SCOPE_PREFIX = "synthetic-canary-"
CANARY_ASSET_CODE = "MCV7-001"
CANARY_TOOL_NAME = "get_asset_details"
STAGE_A_SCOPE_PREFIX = "synthetic-stage-a-"
STAGE_A_TLS_NAME = "stage-a-fixture.invalid"


class SyntheticCanaryPermit(BaseModel):
    """Approval document. Its digest must already be pinned by the scratch budget owner."""

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    enabled: bool
    proof_kind: Literal["synthetic-wire-v1"]
    scope: Annotated[str, Field(pattern=r"^synthetic-canary-[0-9a-f]{8}$")]
    run_id: Identifier
    expires_at: AwareDatetime
    quota_window_ends_at: AwareDatetime
    available_requests: Annotated[int, Field(ge=0, le=2)]
    available_tokens: Annotated[int, Field(ge=0, le=8000)]
    stages: tuple[Literal["investigation"], Literal["synthesis"]]
    model: Literal["openai/gpt-oss-20b"]
    endpoint: Literal["https://api.groq.com/openai/v1/chat/completions"]
    tier: Literal["on_demand"]
    configuration_digest: Digest
    investigation_body_digest: Digest
    synthesis_body_digest: Digest
    input_token_bound: Literal[3072]
    output_token_cap: Literal[512]
    combined_token_bound: Literal[7168]

    def evidence_reference(self) -> str:
        canonical = json.dumps(self.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
        return "mock-permit:" + sha256(canonical.encode()).hexdigest()


class SyntheticStageAPermit(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    enabled: bool
    proof_kind: Literal["synthetic-stage-a-tls-v1"]
    scope: Annotated[str, Field(pattern=r"^synthetic-stage-a-[0-9a-f]{8}$")]
    run_id: Identifier
    expires_at: AwareDatetime
    stage: Literal["investigation"]
    attempts: Literal[1]
    model: Literal["openai/gpt-oss-20b"]
    tier: Literal["on_demand"]
    method: Literal["POST"]
    path: Literal["/openai/v1/chat/completions"]
    relay_ip: IPvAnyAddress
    relay_port: Literal[18443]
    tls_name: Literal["stage-a-fixture.invalid"]
    ca_digest: Digest
    body_digest: Digest
    configuration_digest: Digest
    input_token_bound: Literal[3072]
    output_token_cap: Literal[512]
    quota_observed_at: AwareDatetime
    minute_ends_at: AwareDatetime
    day_ends_at: AwareDatetime
    remaining_minute_requests: int = Field(ge=0)
    remaining_day_requests: int = Field(ge=0)
    remaining_minute_tokens: int = Field(ge=0)
    remaining_day_tokens: int = Field(ge=0)

    def evidence_reference(self) -> str:
        canonical = json.dumps(self.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
        return "mock-stage-a:" + sha256(canonical.encode()).hexdigest()

    def admits_at(self, now: datetime) -> bool:
        return (
            self.enabled
            and self.quota_observed_at <= now < self.quota_observed_at + timedelta(seconds=60)
            and now.astimezone(UTC).date() == self.quota_observed_at.astimezone(UTC).date()
            and now < self.minute_ends_at <= self.quota_observed_at + timedelta(minutes=1)
            and now < self.day_ends_at <= self.quota_observed_at + timedelta(days=1)
            and now < self.expires_at
            and min(self.remaining_minute_requests, self.remaining_day_requests) >= self.attempts
            and min(self.remaining_minute_tokens, self.remaining_day_tokens)
            >= self.input_token_bound + self.output_token_cap
        )


class BudgetPolicy(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    scope: Reference
    version: Reference
    per_run_usd: PositiveAmount
    daily_usd: PositiveAmount
    lease_seconds: int = Field(gt=0, le=3600)


class ReservationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    run_id: Identifier
    task_id: Identifier
    profile_version: Reference
    amount_usd: PositiveAmount
    input_token_bound: int = Field(ge=0, le=2_147_483_647)
    output_token_cap: int = Field(gt=0, le=2_147_483_647)


class VerifiedResolution(BaseModel):
    """Evidence already verified by an authorized maintainer outside this service."""

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    resolution_id: Identifier
    maintainer_id: Reference
    evidence_ref: Reference
    reason_code: Reference
    charge_usd: Amount


class GuardedInferenceProfile(BaseModel):
    """An explicit synthetic test approval. No profile is enabled by default."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    price_version: Reference
    approval_through: date
    input_token_ceiling: int = Field(gt=0, le=10_000_000)
    output_token_cap: int = Field(gt=0, le=10_000_000)
    max_request_bytes: int = Field(gt=0, le=10_000_000)
    inference_deadline_seconds: int = Field(gt=0, le=3600)
