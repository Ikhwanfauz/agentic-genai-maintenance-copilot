from datetime import date
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

Amount = Annotated[Decimal, Field(ge=0, max_digits=24, decimal_places=12)]
PositiveAmount = Annotated[Decimal, Field(gt=0, max_digits=24, decimal_places=12)]
Reference = Annotated[str, Field(min_length=1, max_length=100, pattern=r"^[A-Za-z0-9_.:-]+$")]
Identifier = Annotated[str, Field(pattern=r"^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$")]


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
