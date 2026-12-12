import os
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock

import httpx
import pytest

from app.llm.groq_wire import GROQ_CHAT_URL, GROQ_MODEL, GROQ_TIER, diagnosis_response_format
from scripts import groq_free_canary as canary


def request(*, stage="A", endpoint=GROQ_CHAT_URL, **changes):
    body = {
        "model": GROQ_MODEL,
        "service_tier": GROQ_TIER,
        "reasoning_effort": "low",
        "include_reasoning": False,
        "stream": False,
        "max_completion_tokens": 512,
        "messages": [{"role": "user", "content": "Synthetic pump"}],
    }
    if stage == "A":
        body["tools"] = [{"type": "function", "function": {"name": canary.TOOL_NAME}}]
        body["parallel_tool_calls"] = False
    else:
        body["response_format"] = diagnosis_response_format()
    return httpx.Request("POST", endpoint, json=body | changes)


def test_opt_in_is_explicit_and_provider_key_is_rejected_before_db(monkeypatch, capsys):
    probe = Mock(side_effect=AssertionError("Database identity lookup is too early"))
    monkeypatch.setattr(canary, "verified_engine", probe)
    monkeypatch.setenv("APP_ENV", "test")
    assert canary.main([]) == 2
    with pytest.raises(
        canary.CanaryDenied,
        match="Explicit",
    ):
        canary.run_canary()
    monkeypatch.setenv("GROQ_API_KEY", "irrelevant-synthetic-input")
    with pytest.raises(canary.CanaryDenied, match="Remove GROQ_API_KEY"):
        canary.run_canary(synthetic=True)
    probe.assert_not_called()
    assert "irrelevant-synthetic-input" not in capsys.readouterr().out


def test_final_switch_and_duplicate_stage_are_fail_closed():
    fixture = canary.CanaryFixture()
    with pytest.raises(canary.CanaryDenied, match="Final"):
        fixture(request())
    fixture.armed.set()
    assert fixture(request()).status_code == 200
    fixture.armed.clear()
    with pytest.raises(canary.CanaryDenied, match="Final"):
        fixture(request(stage="B"))
    fixture.armed.set()
    with pytest.raises(canary.CanaryDenied, match="Stage B"):
        fixture(request())
    assert fixture(request(stage="B")).status_code == 200
    with pytest.raises(canary.CanaryDenied, match="Final"):
        fixture(request(stage="B"))
    assert len(fixture.receipts) == 2


def test_parallel_send_is_rejected():
    fixture = canary.CanaryFixture(armed=True)
    with fixture.lock, ThreadPoolExecutor(max_workers=1) as worker:
        with pytest.raises(canary.CanaryDenied, match="Concurrent"):
            worker.submit(fixture, request()).result(timeout=3)
    assert not fixture.receipts


@pytest.mark.parametrize(
    "overrides",
    [
        {"endpoint": "https://wrong.invalid/openai/v1/chat/completions"},
        {"model": "unapproved"},
        {"service_tier": "auto"},
        {"reasoning_effort": "high"},
        {"include_reasoning": True},
        {"stream": True},
        {"parallel_tool_calls": True},
        {"max_completion_tokens": 513},
        {"messages": [{"role": "user", "content": "a" * canary.MAX_BODY_BYTES}]},
    ],
)
def test_final_canary_envelope_rejects_overrides(overrides):
    fixture = canary.CanaryFixture(armed=True)
    with pytest.raises(canary.CanaryDenied):
        fixture(request(**overrides))
    assert not fixture.receipts


@pytest.mark.parametrize("schema", [None, {"type": "json_object"}])
def test_synthesis_requires_complete_strict_schema(schema):
    fixture = canary.CanaryFixture(armed=True)
    fixture(request())
    with pytest.raises(canary.CanaryDenied, match="strict diagnosis"):
        fixture(request(stage="B", response_format=schema))
    assert len(fixture.receipts) == 1


def test_scratch_gate_refuses_existing_v2_test_before_connecting(monkeypatch):
    connect = Mock(side_effect=AssertionError("Wrong database must not connect"))
    monkeypatch.setenv(
        "GROQ_CANARY_SCRATCH_URL",
        "postgresql+psycopg://maintenance_v2_test:fixture@127.0.0.1:15432/maintenance_copilot_v2_test",
    )
    monkeypatch.setenv("GROQ_CANARY_CLUSTER", "123")
    monkeypatch.setenv("GROQ_CANARY_OID", "456")
    monkeypatch.setenv("GROQ_CANARY_MARKER", "groq-canary:" + "a" * 32)
    monkeypatch.setattr(canary, "create_engine", connect)
    with pytest.raises(canary.CanaryDenied, match="Disposable PostgreSQL target"):
        canary.verified_engine()
    connect.assert_not_called()


@pytest.mark.skipif(
    os.environ.get("RUN_GROQ_CANARY_POSTGRES_TESTS") != "1",
    reason="Requires one fresh and identity-checked canary scratch database.",
)
def test_canary_uses_two_mock_sends_and_durable_settlement(monkeypatch):
    blocked = Mock(side_effect=AssertionError("A real HTTP transport was used"))
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", blocked)
    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", blocked)
    monkeypatch.setenv("OPENAI_BASE_URL", "https://override.invalid")
    result = canary.run_canary(synthetic=True)
    assert result["mode"] == "synthetic_only"
    assert result["outcome"] == "insufficient_evidence"
    assert result["work_orders"] == 0 and result["settled"] == 2
    assert result["reserved_tokens"] == 7168
    assert [receipt["stage"] for receipt in result["sends"]] == ["tool_call", "strict_diagnosis"]
    assert all(receipt["mock_input_tokens"] <= 3072 for receipt in result["sends"])
    blocked.assert_not_called()
    with pytest.raises(canary.CanaryDenied, match="fresh, unused"):
        canary.run_canary(synthetic=True)
