from contextlib import nullcontext
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from unittest.mock import Mock

import pytest
from sqlalchemy import event
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.api.routes import agent
from app.api.run_usage import read_run_usage
from app.core.config import Settings
from app.llm.groq_wire import GROQ_MODEL
from app.models.agent_log import AgentRun
from app.models.inference_budget import (
    InferenceBudgetDay,
    InferenceBudgetReservation,
    InferenceBudgetState,
)
from app.models.model_usage import ModelCallAttempt
from app.models.principal import Principal
from app.schemas.actions import WorkOrderApprovalDecisionOutput
from app.schemas.agent_api import AgentRunResponse, ApprovalReceipt
from app.schemas.model_usage import COUNTER_VERSION
from app.schemas.run_usage import RunUsage
from tests.test_m2_access import protected_api as protected_api

NOW = datetime.now(UTC)
ZERO = "0.000000000000"


def attempt(run_id="own", task_id="call-1", **overrides):
    fields = {
        "provider": "azure_openai",
        "deployment": "internal-deployment",
        "configured_model": "internal-deployment",
        "outcome": "returned",
        "provider_attempts": 1,
        "usage_status": "complete",
        "cost_status": "estimated",
        "input_tokens": 0,
        "output_tokens": 0,
        "total_tokens": 0,
        "observations": [{"model": "fixture-model-v1", "price_version": "internal-tariff"}],
        "estimated_cost_usd": Decimal("0.000000000003"),
    }
    return ModelCallAttempt(
        run_id=run_id,
        task_id=task_id,
        purpose="investigation",
        started_at=NOW,
        **(fields | overrides),
    )


def reservation(task_id, state, *, run_id="own", held="0.020000000001", charge=None):
    return InferenceBudgetReservation(
        run_id=run_id,
        task_id=task_id,
        budget_id=1,
        utc_day=NOW.date(),
        policy_version="private-policy",
        profile_version="internal-tariff",
        state=state,
        reserved_usd=Decimal(held),
        charge_usd=Decimal(charge) if charge is not None else None,
        input_token_bound=10,
        output_token_cap=10,
        created_at=NOW,
        expires_at=NOW + timedelta(minutes=1),
        dispatch_at=None if state in {"reserved", "cancelled"} else NOW,
        unresolved_at=NOW if state == "unresolved" else None,
        result_at=NOW if charge is not None else None,
        closed_at=NOW if state in {"cancelled", "settled"} else None,
    )


@pytest.fixture
def usage_api(protected_api, monkeypatch):
    client, token, runtime, engine, _ = protected_api
    with Session(engine) as database, database.begin():
        for run_id, owner_id in (("own", "op"), ("other", "peer"), ("super-own", "super")):
            run = database.get(AgentRun, run_id) or AgentRun(
                id=run_id, thread_id=run_id, owner_id=owner_id, user_query="Synthetic fixture."
            )
            run.status = "completed"
            run.completed_at = NOW
            run.checkpoint_backend = "postgres"
            run.usage_accounting_version = COUNTER_VERSION
            database.add(run)
        database.add(
            InferenceBudgetState(
                id=1,
                scope="synthetic",
                policy_version="private-policy",
                per_run_usd=Decimal("0.25"),
                daily_usd=Decimal("1.00"),
                lease_seconds=60,
                opening_evidence_ref="internal-opening-evidence",
                opening_utc_day=NOW.date(),
                outstanding_usd=Decimal(0),
            )
        )
        database.add(InferenceBudgetDay(budget_id=1, utc_day=NOW.date(), settled_usd=Decimal(0)))

    def run_detail(_database, _graph, run_id, **_kwargs):
        return AgentRunResponse(
            run_id=run_id, thread_id=run_id, status="completed", started_at=NOW, completed_at=NOW
        )

    monkeypatch.setattr(agent, "get_agent_graph", Mock())
    monkeypatch.setattr(agent, "get_agent_run", run_detail)
    monkeypatch.setattr(agent, "get_settings", lambda: Settings(_env_file=None))
    queries = []

    def capture_sql(_conn, _cursor, sql, *_args):
        if "model_call_attempts" in sql and sql.lstrip().upper().startswith("SELECT"):
            queries.append(sql)

    event.listen(engine, "before_cursor_execute", capture_sql)
    yield client, token, engine, queries
    event.remove(engine, "before_cursor_execute", capture_sql)
    runtime.assert_not_called()


def test_owner_only_exact_projection_and_history(usage_api):
    client, token, engine, queries = usage_api
    with Session(engine) as database, database.begin():
        database.add_all(
            [
                attempt(),
                attempt(task_id="call-2"),
                attempt(run_id="other", input_tokens=23),
                attempt(run_id="super-own", estimated_cost_usd=Decimal(0)),
                reservation("call-1", "settled", run_id="other", charge="0.02"),
            ]
        )

    response = client.get("/agent/runs/own", headers=token())
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    assert response.json()["usage"] == {
        "accounting_state": "complete",
        "provider": "azure_openai",
        "model": "fixture-model-v1",
        "observed_model_calls": 2,
        "observed_input_tokens": 0,
        "observed_output_tokens": 0,
        "observed_total_tokens": 0,
        "cost_state": "estimated",
        "estimated_cost_usd": "0.000000000006",
        "budget": {
            "state": "not_recorded",
            "held_usd": None,
            "unresolved_usd": None,
            "overage": None,
        },
    }
    assert len(queries) == 1
    assert "internal-" not in response.text
    assert "inference_budget_state" not in queries[0]
    assert "configured_model" not in queries[0]

    history = client.get("/agent/runs", headers=token()).json()
    assert history["items"]
    assert all(
        set(item) == {"run_id", "status", "started_at", "completed_at"} for item in history["items"]
    )
    assert client.get("/agent/runs/other", headers=token()).status_code == 404
    assert client.get("/agent/runs/own", headers=token(sub="peer")).status_code == 404
    assert client.get("/agent/runs/expired", headers=token()).status_code == 404
    assert client.get("/agent/runs/own").status_code == 401
    supervisor = token(sub="supervisor")
    review = client.get("/agent/runs/own", headers=supervisor)
    assert review.status_code == 200 and "usage" not in review.json()
    assert len(queries) == 1

    peer_view = client.get("/agent/runs/other", headers=token(sub="peer")).json()
    assert peer_view["usage"]["observed_input_tokens"] == 23
    super_view = client.get("/agent/runs/super-own", headers=supervisor).json()
    assert super_view["usage"]["estimated_cost_usd"] == ZERO

    with Session(engine) as database, database.begin():
        database.get(Principal, "super").role = "operator"
        database.get(Principal, "op").active = False
    downgraded = client.get(
        "/agent/runs/own", headers=supervisor | {"X-Workspace-Expected-Role": "supervisor"}
    )
    assert downgraded.status_code == 409 and "usage" not in downgraded.json()
    for headers, expected in ((token(), 403), (token(exp=1), 401), (supervisor, 404)):
        response = client.get("/agent/runs/own", headers=headers)
        assert response.status_code == expected and "usage" not in response.json()
    assert len(queries) == 3


def test_groq_usage_label_and_cost_are_owner_only(usage_api):
    client, token, engine, queries = usage_api
    with Session(engine) as database, database.begin():
        database.add(
            attempt(
                provider="groq",
                deployment=None,
                configured_model=GROQ_MODEL,
                observations=[{"model": GROQ_MODEL}],
            )
        )

    response = client.get("/agent/runs/own", headers=token())
    assert response.status_code == 200 and response.headers["Cache-Control"] == "no-store"
    assert response.json()["usage"]["provider"] == "groq"
    assert response.json()["usage"]["model"] == GROQ_MODEL
    assert response.json()["usage"]["estimated_cost_usd"] == "0.000000000003"
    review = client.get("/agent/runs/own", headers=token(sub="supervisor"))
    assert review.status_code == 200 and "usage" not in review.json()
    assert client.get("/agent/runs/own", headers=token(sub="peer")).status_code == 404
    assert len(queries) == 1


@pytest.mark.parametrize("sync", ["pending", "blocked"])
def test_approval_receipt_keeps_decision_but_usage_is_owner_only(usage_api, monkeypatch, sync):
    client, token, engine, queries = usage_api
    with Session(engine) as database, database.begin():
        database.add(attempt())
        reviewer = database.get(Principal, "super")
        assert read_run_usage(database, "own", reviewer) is None
    queries.clear()
    receipt = ApprovalReceipt(
        run_id="own",
        approval_sync=sync,
        approval_decision=WorkOrderApprovalDecisionOutput(
            work_order_id=1,
            work_order_number="WO-FIXTURE",
            approval_id=2,
            request_version=1,
            decision="approved",
            work_order_status="approved",
            decided_by="fixture-supervisor",
            decided_at=NOW,
            decision_reason="Synthetic approval reason.",
            decision_applied=True,
        ),
    )
    monkeypatch.setattr(
        agent,
        "get_settings",
        lambda: Settings(langgraph_checkpoint_backend="postgres", _env_file=None),
    )
    monkeypatch.setattr(agent, "approval_receipt", Mock(return_value=receipt))
    monkeypatch.setattr(
        agent, "get_agent_graph", Mock(side_effect=AssertionError("Receipt loaded graph"))
    )

    path = "/agent/runs/own"
    review = client.get(path, headers=token(sub="supervisor"))
    assert review.status_code == 200 and review.json() == receipt.model_dump(mode="json")
    assert not queries
    owned = client.get(path, headers=token())
    assert owned.status_code == 200
    body = owned.json()
    assert body.pop("usage")["observed_model_calls"] == 1
    assert body == receipt.model_dump(mode="json")


def test_partial_usage_with_unresolved_holds_and_recorded_overage(usage_api):
    client, token, engine, _ = usage_api
    with Session(engine) as database, database.begin():
        database.add_all(
            [
                attempt(
                    task_id="partial",
                    usage_status="partial",
                    cost_status="unknown",
                    input_tokens=7,
                    output_tokens=None,
                    total_tokens=None,
                    estimated_cost_usd=None,
                ),
                attempt(
                    task_id="uncertain",
                    outcome="started",
                    provider_attempts=None,
                    usage_status="unknown",
                    input_tokens=None,
                    output_tokens=None,
                    total_tokens=None,
                    observations=None,
                ),
                attempt(task_id="rated", input_tokens=2, output_tokens=2, total_tokens=4),
                reservation("uncertain", "unresolved"),
                reservation("rated", "result_received", held="0.01", charge="0.030000000002"),
            ]
        )
    result = client.get("/agent/runs/own", headers=token()).json()["usage"]
    assert result["accounting_state"] == "partial"
    assert result["observed_model_calls"] == 2
    assert (
        result["observed_input_tokens"],
        result["observed_output_tokens"],
        result["observed_total_tokens"],
    ) == (9, 2, 4)
    assert result["cost_state"] == "unknown" and result["estimated_cost_usd"] is None
    assert result["model"] is None
    assert result["budget"] == {
        "state": "unresolved",
        "held_usd": "0.050000000003",
        "unresolved_usd": "0.020000000001",
        "overage": True,
    }


@pytest.mark.parametrize(
    ("scenario", "accounting_state", "calls", "cost_state", "budget_state"),
    [
        ("legacy", "legacy", None, "unknown", "not_recorded"),
        ("terminal", "no_calls", 0, "not_applicable", "not_recorded"),
        ("active", "unknown", None, "unknown", "not_recorded"),
        ("cancelled", "no_calls", 0, "not_applicable", "not_sent"),
        ("reserved", "unknown", None, "unknown", "reserved"),
        ("dispatch_authorized", "unknown", None, "unknown", "in_progress"),
        ("unpriced", "complete", 1, "unpriced", "not_recorded"),
        ("manually_resolved", "unknown", 1, "unknown", "settled"),
        ("observed_unknown", "unknown", 1, "unknown", "not_recorded"),
    ],
)
def test_projection_distinguishes_legacy_zero_and_unknown(
    usage_api, scenario, accounting_state, calls, cost_state, budget_state
):
    client, token, engine, _ = usage_api
    with Session(engine) as database, database.begin():
        run = database.get(AgentRun, "own")
        if scenario == "legacy":
            run.usage_accounting_version = None
            run.model_calls, run.total_tokens, run.estimated_cost_usd = 5, 9, 2.50
        elif scenario == "active":
            run.status, run.completed_at = "running", None
        elif scenario in {"cancelled", "reserved", "dispatch_authorized"}:
            cancelled = scenario == "cancelled"
            database.add(
                attempt(
                    outcome="not_sent" if cancelled else "started",
                    provider_attempts=0 if cancelled else None,
                    usage_status="not_sent" if cancelled else "unknown",
                    cost_status="unknown",
                    input_tokens=None,
                    output_tokens=None,
                    total_tokens=None,
                    observations=None,
                    estimated_cost_usd=None,
                )
            )
            database.add(reservation("call-1", scenario))
        elif scenario == "unpriced":
            database.add(
                attempt(
                    cost_status="unpriced",
                    estimated_cost_usd=None,
                    observations=[{"model": "internal-deployment"}],
                )
            )
        elif scenario in {"manually_resolved", "observed_unknown"}:
            database.add(
                attempt(
                    outcome="uncertain",
                    usage_status="unknown",
                    cost_status="unknown",
                    input_tokens=None,
                    output_tokens=None,
                    total_tokens=None,
                    observations=None,
                    estimated_cost_usd=None,
                )
            )
            if scenario == "manually_resolved":
                resolved = reservation("call-1", "settled", charge="0.03")
                resolved.result_at = None
                resolved.resolution_id = "private-resolution-id"
                resolved.maintainer_id = "private-maintainer"
                resolved.evidence_ref = "private-evidence"
                resolved.reason_code = "private-reason"
                database.add(resolved)

    response = client.get("/agent/runs/own", headers=token())
    result = response.json()["usage"]
    assert result["accounting_state"] == accounting_state
    assert result["observed_model_calls"] == calls
    assert result["observed_total_tokens"] == (0 if scenario == "unpriced" else None)
    assert result["cost_state"] == cost_state and result["estimated_cost_usd"] is None
    assert result["budget"]["state"] == budget_state
    assert result["model"] is None
    if scenario == "manually_resolved":
        assert result["budget"]["held_usd"] == ZERO
        assert result["budget"]["overage"] is True
        assert "private-" not in response.text


def test_unavailable_owner_projection_preserves_detail(usage_api):
    client, token, engine, _ = usage_api

    def fail_usage_read(_conn, _cursor, sql, *_args):
        if "FROM agent_runs LEFT OUTER JOIN model_call_attempts" in sql:
            raise OperationalError(sql, {}, RuntimeError("synthetic private persistence error"))

    event.listen(engine, "before_cursor_execute", fail_usage_read)
    try:
        response = client.get("/agent/runs/own", headers=token())
    finally:
        event.remove(engine, "before_cursor_execute", fail_usage_read)
    assert response.status_code == 200
    assert response.json()["run_id"] == "own"
    assert response.json()["usage"] is None
    assert "persistence error" not in response.text


def test_exact_money_wire_shape_rejects_json_numbers():
    amount = "123456789012.123456789012"
    usage = RunUsage(accounting_state="complete", cost_state="estimated", estimated_cost_usd=amount)
    assert f'"estimated_cost_usd":"{amount}"' in usage.model_dump_json()
    with pytest.raises(ValueError):
        RunUsage.model_validate({"accounting_state": "complete", "estimated_cost_usd": 1.2})


def test_postgresql_projection_extracts_only_the_model_label():
    database = Mock(spec=Session)
    database.begin_nested.return_value = nullcontext()
    database.execute.return_value.all.return_value = []
    owner = Principal(id="fixture-owner", role="supervisor")

    assert read_run_usage(database, "fixture-run", owner) is None

    (statement,) = database.execute.call_args.args
    compiled = statement.compile(dialect=postgresql.dialect())
    sql = str(compiled)
    assert "observations ->" in sql and "->>" in sql
    assert "model" in compiled.params.values()
    assert "agent_runs.owner_id =" in sql
    assert "inference_budget_reservations.task_id = model_call_attempts.task_id" in sql
