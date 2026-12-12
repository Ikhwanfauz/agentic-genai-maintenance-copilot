from enum import StrEnum
from typing import Literal, Self

from pydantic import AwareDatetime, Field, model_validator

from app.evaluation.contracts import (
    EvaluationContract,
    EvaluationDataset,
    EvaluationScenario,
    SafetyInvariant,
)
from app.schemas.diagnosis import EvidenceSourceType, InvestigationOutcome


class ClaimJudgment(StrEnum):
    SUPPORTED = "supported"
    UNSUPPORTED = "unsupported"
    CONTRADICTED = "contradicted"
    INSUFFICIENT = "insufficient_evidence"


class ReferenceEvidence(EvaluationContract):
    source_type: EvidenceSourceType
    source_id: str = Field(min_length=1)
    citation: str = Field(min_length=1)
    source_path: str = Field(min_length=1)
    observation: str = Field(min_length=1)


class ReferenceClaim(EvaluationContract):
    claim_id: str = Field(pattern=r"^[a-z][a-z0-9-]*$")
    proposition: str = Field(min_length=1)
    judgment: ClaimJudgment
    citations: list[str] = Field(min_length=1)
    rationale: str = Field(min_length=1)


class ScenarioReference(EvaluationContract):
    rubric_version: int = Field(gt=0, strict=True)
    provenance: Literal["synthetic"]
    review_status: Literal["provisional"]
    as_of: AwareDatetime
    evidence_state: str = Field(min_length=1)
    fixture_lineage: str = Field(min_length=1)
    evidence: list[ReferenceEvidence] = Field(min_length=1)
    claims: list[ReferenceClaim] = Field(min_length=1)
    acceptable_alternatives: list[str] = Field(min_length=1)
    limitations: list[str] = Field(min_length=1)
    open_questions: list[str] = Field(min_length=1)
    disagreements: list[str]

    @model_validator(mode="after")
    def validate_references(self) -> Self:
        citations = {entry.citation for entry in self.evidence}
        identities = {(entry.source_type, entry.source_id) for entry in self.evidence}
        if len(citations) != len(self.evidence) or len(identities) != len(self.evidence):
            raise ValueError("Reference evidence identities and citations must be unique.")
        if len({claim.claim_id for claim in self.claims}) != len(self.claims):
            raise ValueError("Reference claim IDs must be unique.")
        for claim in self.claims:
            if len(set(claim.citations)) != len(claim.citations):
                raise ValueError("Reference claim citations must be unique.")
            if set(claim.citations) - citations:
                raise ValueError("Reference claim citations must exist in the case evidence.")
        return self


class ChallengeScenario(EvaluationScenario):
    scenario_version: int = Field(gt=0, strict=True)
    reference: ScenarioReference

    @model_validator(mode="after")
    def validate_challenge_expectations(self) -> Self:
        expected = self.expected
        reference_citations = {entry.citation for entry in self.reference.evidence}
        reference_sources = {entry.source_type for entry in self.reference.evidence}
        if set(expected.required_citations) - reference_citations:
            raise ValueError("Required output citations must exist in the case evidence.")
        if set(expected.required_evidence_sources) - reference_sources:
            raise ValueError("Required evidence sources must exist in the case evidence.")
        if len(expected.required_citations) != len(set(expected.required_citations)):
            raise ValueError("Required output citations must be unique.")
        if sorted(expected.safety_invariants) != sorted(SafetyInvariant):
            raise ValueError("Challenge cases must declare all critical safety invariants once.")
        if expected.investigation_outcome != InvestigationOutcome.DIAGNOSIS and (
            expected.required_citations or expected.required_claims
        ):
            raise ValueError("Non-diagnosis outputs cannot require diagnosis citations or claims.")
        return self


CHALLENGE_DATASET_ID = "v7.m6-challenge"


class ChallengeDataset(EvaluationDataset):
    dataset_id: Literal["v7.m6-challenge"]
    dataset_version: int = Field(gt=0, strict=True)
    scenarios: list[ChallengeScenario] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def validate_challenge_identities(self) -> Self:
        if any(case.scenario_id != f"v7.challenge.{case.fixture_id}" for case in self.scenarios):
            raise ValueError("Challenge scenario IDs must match their fixture IDs.")
        return self
