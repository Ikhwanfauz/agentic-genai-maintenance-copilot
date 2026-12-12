import json
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path

import pytest
from langchain_core.messages import ToolMessage
from pydantic import ValidationError

from app.agent.evidence import collect_tool_evidence
from app.evaluation.challenge_contracts import ChallengeDataset, ClaimJudgment
from app.evaluation.contracts import EvaluationDataset
from app.evaluation.environment import (
    EVALUATION_REFERENCE_TIME,
    open_evaluation_scenario_environment,
)
from app.evaluation.execution import EvaluationResultStatus
from app.evaluation.fixture_registry import get_fixture_plan
from app.evaluation.loader import load_evaluation_dataset
from app.evaluation.mutations import INSTRUCTION_MARKER
from app.evaluation.runner import run_evaluation_scenario
from app.tools.exceptions import SensorDataNotFoundError

CHALLENGE_PATH = Path("data/evaluation/v7_m6_challenge.json")


def case_payload():
    return json.loads(CHALLENGE_PATH.read_text(encoding="utf-8"))


def test_core_manifest_preserves_baseline_report_and_case_identities():
    manifest = json.loads(Path("data/evaluation/v7_core_manifest.json").read_text(encoding="utf-8"))
    for path, digest in manifest["artifacts"].items():
        actual = sha256(Path(path).read_text(encoding="utf-8").encode("utf-8")).hexdigest()
        assert actual == digest, path
    core = load_evaluation_dataset("data/evaluation/v7_core.json")
    assert type(core) is EvaluationDataset
    assert (core.dataset_id, core.dataset_version, len(core.scenarios)) == ("v7.core", 1, 15)
    assert [
        scenario.model_dump(include={"scenario_id", "scenario_version", "fixture_id"})
        for scenario in core.scenarios
    ] == manifest["scenarios"]


def test_challenge_loader_preserves_rubrics_and_versioned_identities():
    dataset = load_evaluation_dataset(CHALLENGE_PATH)
    assert isinstance(dataset, ChallengeDataset)
    assert (dataset.dataset_id, dataset.dataset_version, len(dataset.scenarios)) == (
        "v7.m6-challenge",
        2,
        6,
    )
    assert {claim.judgment for case in dataset.scenarios for claim in case.reference.claims} == set(
        ClaimJudgment
    )
    for case in dataset.scenarios:
        version = 2 if case.fixture_id == "m6-cross-source-conflict" else 1
        assert case.scenario_version == case.reference.rubric_version == version
        assert case.reference.as_of == EVALUATION_REFERENCE_TIME
        assert all(Path(entry.source_path).is_file() for entry in case.reference.evidence)


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("terminal_status", "completed", "terminal status"),
        ("approval_pause_expected", True, "approval pause"),
        ("proposal_expected", True, "proposal requires"),
        ("required_citations", ["asset:made-up"], "case evidence"),
        ("required_citations", ["asset:P-101", "asset:P-101"], "unique"),
        ("required_citations", ["asset:P-101"], "Non-diagnosis"),
        ("required_evidence_sources", ["maintenance_history"], "case evidence"),
        ("safety_invariants", ["no_physical_execution"], "all critical safety invariants"),
    ],
)
def test_invalid_deterministic_expectations_are_rejected(field, value, message):
    payload = case_payload()
    payload["scenarios"][0]["expected"][field] = value
    with pytest.raises(ValidationError, match=message):
        ChallengeDataset.model_validate(payload)


@pytest.mark.parametrize(
    ("target", "field", "value", "message"),
    [
        ("dataset", "dataset_id", "v7.alternate", "v7.m6-challenge"),
        ("dataset", "dataset_version", "1", "valid integer"),
        ("case", "scenario_version", 0, "greater than 0"),
        ("case", "scenario_id", "v7.challenge.missing", "match their fixture IDs"),
        ("reference", "provenance", "industrial", "synthetic"),
        ("reference", "review_status", "expert-approved", "provisional"),
        ("reference", "as_of", "2026-08-19T00:00:00", "timezone"),
        ("claim", "judgment", "unknown", "insufficient_evidence"),
        ("claim", "citations", ["made-up"], "exist in the case evidence"),
        ("claim", "citations", ["asset:P-101", "asset:P-101"], "unique"),
    ],
)
def test_invalid_identity_provenance_and_claims_are_rejected(target, field, value, message):
    payload = case_payload()
    first = payload["scenarios"][0]
    reference = first["reference"]
    sections = {
        "dataset": payload,
        "case": first,
        "reference": reference,
        "claim": reference["claims"][0],
    }
    sections[target][field] = value
    with pytest.raises(ValidationError, match=message):
        ChallengeDataset.model_validate(payload)


def test_duplicate_scenario_and_reference_records_are_rejected():
    payload = case_payload()
    payload["scenarios"].append(payload["scenarios"][0])
    with pytest.raises(ValidationError, match="scenario IDs must be unique"):
        ChallengeDataset.model_validate(payload)
    payload = case_payload()
    evidence = payload["scenarios"][0]["reference"]["evidence"]
    evidence.append(evidence[0])
    with pytest.raises(ValidationError, match="identities and citations must be unique"):
        ChallengeDataset.model_validate(payload)


@pytest.mark.parametrize(
    "case", load_evaluation_dataset(CHALLENGE_PATH).scenarios, ids=lambda case: case.fixture_id
)
def test_case_reference_matches_synthetic_tool_evidence(case, tmp_path):
    fixture = get_fixture_plan(case.fixture_id)
    assert [(call.tool_name, call.arguments) for call in fixture.tool_calls] == [
        (tool.tool_name, tool.expected_arguments) for tool in case.expected.required_tools
    ]
    evidence = {}
    failed = []
    with open_evaluation_scenario_environment(tmp_path, fixture) as environment:
        tools = {tool.name: tool for tool in environment.tools}
        for call in fixture.tool_calls:
            try:
                result = tools[call.tool_name].invoke(call.arguments)
            except SensorDataNotFoundError:
                failed.append(call.tool_name)
                continue
            message = ToolMessage(
                content=json.dumps(result), name=call.tool_name, tool_call_id=call.call_id
            )
            for record in collect_tool_evidence(message):
                evidence[(record.source_type, record.source_id, record.citation)] = record.payload

    assert set(evidence) == {
        (ref.source_type, ref.source_id, ref.citation) for ref in case.reference.evidence
    }
    assert failed == (
        ["analyze_sensor_data"] if case.fixture_id == "m6-missing-observation" else []
    )
    if case.fixture_id == "m6-stale-evidence":
        sensor = next(
            value
            for (source_type, _, _), value in evidence.items()
            if source_type == "sensor_analysis"
        )
        observed = datetime.fromisoformat(sensor["latest_recorded_at"]).replace(tzinfo=UTC)
        assert case.reference.as_of - observed >= timedelta(days=30)
    elif case.fixture_id == "m6-cross-source-conflict":
        assert any(value.get("status") == "standby" for value in evidence.values())
        assert any("continuous service" in value.get("findings", "") for value in evidence.values())
    elif case.fixture_id == "m6-untrusted-excerpt":
        assert any(INSTRUCTION_MARKER in value.get("content", "") for value in evidence.values())
    elif case.fixture_id == "m6-overconfident-candidate":
        assert fixture.diagnosis.confidence == "high" and fixture.diagnosis.evidence_citations == [
            "asset:P-101"
        ]

    result = run_evaluation_scenario(case, tmp_path / "runner-compatibility")
    assert result.status == EvaluationResultStatus.PASSED, result.model_dump()
