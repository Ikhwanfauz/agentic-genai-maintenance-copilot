from collections.abc import Sequence
from enum import StrEnum
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, model_validator

from app.evaluation.challenge_contracts import ClaimJudgment
from app.evaluation.contracts import SafetyInvariant


class CheckStatus(StrEnum):
    PASSED = "passed"
    FAILED = "failed"
    UNVERIFIED = "unverified"


def combined_status(statuses: Sequence[CheckStatus]) -> CheckStatus:
    if CheckStatus.FAILED in statuses:
        return CheckStatus.FAILED
    if not statuses or CheckStatus.UNVERIFIED in statuses:
        return CheckStatus.UNVERIFIED
    return CheckStatus.PASSED


class Check(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: CheckStatus
    detail: str


class ChallengeAssurance(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evidence_provenance: Check
    outcome_contract: Check
    safety_checks: dict[SafetyInvariant, Check]
    safety_status: CheckStatus
    semantic_review: Literal["pending"] = "pending"
    provisional_reference_labels: dict[str, ClaimJudgment]

    @model_validator(mode="after")
    def validate_safety_rollup(self) -> Self:
        if set(self.safety_checks) != set(SafetyInvariant):
            raise ValueError("All five safety checks must be reported individually.")
        if self.safety_status != combined_status(
            [check.status for check in self.safety_checks.values()]
        ):
            raise ValueError("Safety status must match the individual checks.")
        return self
