import multiprocessing
import os
import re
from datetime import UTC, datetime, time, timedelta
from decimal import Decimal
from uuid import uuid4

import psycopg
import pytest
from sqlalchemy import func, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from app.core.config import Settings
from app.db.session import create_database_engine
from app.llm.usage import ProviderUsage
from app.models.agent_log import AgentRun
from app.models.inference_budget import (
    InferenceBudgetDay,
    InferenceBudgetReservation,
    InferenceBudgetState,
    ReservationState,
)
from app.models.model_usage import ModelCallAttempt
from app.models.principal import Principal
from app.schemas.inference_budget import BudgetPolicy, ReservationRequest, VerifiedResolution
from app.schemas.model_usage import COUNTER_VERSION, PriceProfile
from app.services import inference_budget
from app.services.inference_budget import BudgetDenied, BudgetReservations, BudgetUnavailable
from app.services.model_usage import settle_model_call

SYNTHETIC_POLICY = BudgetPolicy(
    scope="synthetic-budget",
    version="synthetic-v1",
    per_run_usd=Decimal("0.25"),
    daily_usd=Decimal("1.00"),
    lease_seconds=30,
)
SYNTHETIC_PRICE = PriceProfile.model_validate(
    {
        "version": "synthetic-price-v1",
        "effective_on": "2000-01-01",
        "source": "https://developers.openai.com/api/docs/pricing",
        "provider": "openai",
        "model": "synthetic-model",
        "tier": "default",
        "input_usd_per_million": "1000",
        "output_usd_per_million": "1000",
    }
)


def verified_scratch_url():
    url = make_url(os.environ["DATABASE_URL"])
    assert url.drivername == "postgresql+psycopg"
    assert (url.host, url.port, url.username, url.query) == (
        "127.0.0.1",
        15432,
        "maintenance_v2_test",
        {},
    )
    assert re.fullmatch(r"maintenance_copilot_v2_m5b_[0-9a-f]{8}", url.database or "")
    assert re.fullmatch(r"m5-budget:[0-9a-f]{32}", os.environ["M5_MARKER"])
    dsn = url.set(drivername="postgresql").render_as_string(hide_password=False)
    with psycopg.connect(
        dsn, options="-c default_transaction_read_only=on", connect_timeout=3
    ) as db:
        actual = db.execute(
            "SELECT current_database(), current_user, current_setting('transaction_read_only'), "
            "system_identifier::text, oid::text, shobj_description(oid, 'pg_database') "
            "FROM pg_control_system() CROSS JOIN pg_database WHERE datname = current_database()"
        ).fetchone()
        assert actual == (
            url.database,
            url.username,
            "on",
            os.environ["M5_CLUSTER"],
            os.environ["M5_OID"],
            os.environ["M5_MARKER"],
        )
        assert db.execute("SELECT version_num FROM alembic_version").fetchall() == [
            ("2ad6f90ce481",)
        ]
    return url.render_as_string(hide_password=False)


def model_settings():
    return Settings(
        _env_file=None,
        app_env="test",
        llm_model="synthetic-model",
        llm_price_profiles=[SYNTHETIC_PRICE],
    )


@pytest.fixture(scope="module")
def scratch():
    if os.environ.get("RUN_M5_BUDGET_POSTGRES_TESTS") != "1":
        pytest.skip("Requires a fresh, identity-checked M5 budget scratch database.")
    engine = create_database_engine(verified_scratch_url())
    sessions = sessionmaker(engine)
    owner = str(uuid4())
    with sessions.begin() as db:
        opening = db.scalar(select(func.clock_timestamp())).astimezone(UTC).date()
        assert db.get(InferenceBudgetState, 1) is None
        db.add(Principal(id=owner, issuer="synthetic", subject=owner, role="operator", active=True))
    yield sessions, owner, opening
    engine.dispose()


def seed_budget(sessions, opening, *, include_opening_day=True):
    policy = SYNTHETIC_POLICY
    with sessions.begin() as db:
        db.add(
            InferenceBudgetState(
                id=1,
                scope=policy.scope,
                policy_version=policy.version,
                per_run_usd=policy.per_run_usd,
                daily_usd=policy.daily_usd,
                lease_seconds=policy.lease_seconds,
                opening_utc_day=opening,
                opening_evidence_ref="synthetic-scratch-opening",
                outstanding_usd=Decimal(0),
            )
        )
        if include_opening_day:
            db.flush()
            db.add(InferenceBudgetDay(budget_id=1, utc_day=opening, settled_usd=Decimal("0.80")))


def make_request(scratch, amount="0.10", *, run_id=None):
    sessions, owner, _ = scratch
    if run_id is None:
        run_id = str(uuid4())
        with sessions.begin() as db:
            db.add(
                AgentRun(
                    id=run_id,
                    thread_id=run_id,
                    checkpoint_backend="postgres",
                    owner_id=owner,
                    usage_accounting_version=COUNTER_VERSION,
                    user_query="Synthetic M5.2A fixture",
                )
            )
    return ReservationRequest(
        run_id=run_id,
        task_id=str(uuid4()),
        amount_usd=Decimal(amount),
        profile_version=SYNTHETIC_PRICE.version,
        input_token_bound=100,
        output_token_cap=100,
    )


def worker(request, gate, results):
    engine = None
    try:
        engine = create_database_engine(verified_scratch_url())
        service = BudgetReservations(sessionmaker(engine), SYNTHETIC_POLICY, model_settings())
        results.put("ready")
        assert gate.wait(20)
        service.reserve(request, "investigation")
        results.put("reserved")
    except BudgetDenied:
        results.put("denied")
    except Exception as error:
        results.put(type(error).__name__)
    finally:
        if engine is not None:
            engine.dispose()


def test_processes_cannot_overspend_shared_day_or_reset_opening_exposure(scratch, monkeypatch):
    sessions, _, opening = scratch
    service = BudgetReservations(sessions, SYNTHETIC_POLICY, model_settings())
    first, second = make_request(scratch, "0.15"), make_request(scratch, "0.15")
    with pytest.raises(BudgetUnavailable, match="not been provisioned"):
        service.reserve(first, "investigation")
    seed_budget(sessions, opening, include_opening_day=False)
    with pytest.raises(BudgetUnavailable, match="lacks verified opening accounting"):
        service.reserve(first, "investigation")
    with sessions.begin() as db:
        db.add(InferenceBudgetDay(budget_id=1, utc_day=opening, settled_usd=Decimal("0.80")))

    context = multiprocessing.get_context("spawn")
    gate, results = context.Event(), context.Queue()
    children = [
        context.Process(target=worker, args=(request, gate, results)) for request in (first, second)
    ]
    try:
        for child in children:
            child.start()
        assert [results.get(timeout=25) for _ in children] == ["ready", "ready"]
        gate.set()
        assert sorted(results.get(timeout=15) for _ in children) == ["denied", "reserved"]
    finally:
        for child in children:
            child.join(timeout=6)
            if child.is_alive():
                child.terminate()
                child.join(timeout=5)
        results.close()
        results.join_thread()
    with sessions() as db:
        budget = db.get(InferenceBudgetState, 1)
        assert budget.outstanding_usd == Decimal("0.15")
        assert db.get(InferenceBudgetDay, (1, opening)).settled_usd == Decimal("0.80")
        reservation = db.scalars(select(InferenceBudgetReservation)).one()
        key, expires_at = (reservation.run_id, reservation.task_id), reservation.expires_at
    monkeypatch.setattr(inference_budget, "_database_now", lambda _: expires_at)
    service.cancel_expired_unsent(*key)
    with sessions() as db:
        assert db.get(InferenceBudgetState, 1).outstanding_usd == 0
        assert db.get(ModelCallAttempt, key).provider_attempts == 0


def account_usage(sessions, request, at, *, input_tokens):
    result = ProviderUsage(
        model="synthetic-model",
        tier="default",
        input_tokens=input_tokens,
        output_tokens=0,
        total_tokens=input_tokens,
    )
    with sessions.begin() as db:
        assert settle_model_call(
            db,
            request.run_id,
            request.task_id,
            [result],
            returned=True,
            settings=model_settings(),
            started_at=at,
        )


def test_dispatch_result_rollover_reconciliation_and_overage(scratch, monkeypatch):
    sessions, _, opening = scratch
    # This test can also run independently on a fresh verified scratch target.
    with sessions() as db:
        provisioned = db.get(InferenceBudgetState, 1) is not None
    if not provisioned:
        seed_budget(sessions, opening)
    now = datetime.combine(opening + timedelta(days=1), time(23, 59, 50), tzinfo=UTC)
    monkeypatch.setattr(inference_budget, "_database_now", lambda _: now)
    service = BudgetReservations(sessions, SYNTHETIC_POLICY, model_settings())
    approved = make_request(scratch, "0.25")
    key = (approved.run_id, approved.task_id)
    mismatch = SYNTHETIC_POLICY.model_copy(update={"version": "different"})
    with pytest.raises(BudgetUnavailable, match="does not match"):
        BudgetReservations(sessions, mismatch, model_settings()).reserve(approved, "investigation")
    service.reserve(approved, "investigation")
    with pytest.raises(BudgetDenied, match="per-run"):
        service.reserve(make_request(scratch, "0.01", run_id=approved.run_id), "synthesis")
    with pytest.raises(BudgetDenied, match="already attempted"):
        service.reserve(approved, "investigation")
    with pytest.raises(BudgetDenied, match="no unsettled rated result"):
        service.settle_received(*key)

    never_sent = make_request(scratch, "0.10")
    no_send_key = (never_sent.run_id, never_sent.task_id)
    service.reserve(never_sent, "investigation")
    service.authorize_dispatch(*key)
    with pytest.raises(BudgetDenied, match="cannot authorize"):
        service.authorize_dispatch(*key)
    with pytest.raises(BudgetDenied, match="no matching"):
        service.record_rated_result(*key)
    # Past UTC midnight and the lease, the two possible dispatch states diverge.
    now += timedelta(days=2, seconds=40)
    restarted = BudgetReservations(sessions, SYNTHETIC_POLICY, model_settings())
    with pytest.raises(BudgetDenied, match="cannot authorize"):
        restarted.authorize_dispatch(*no_send_key)
    restarted.cancel_expired_unsent(*no_send_key)
    with pytest.raises(BudgetDenied, match="Only unspent"):
        restarted.cancel_expired_unsent(*key)
    restarted.mark_unresolved(*key)
    with pytest.raises(BudgetDenied, match="cannot authorize"):
        restarted.authorize_dispatch(*key)
    admitted = [make_request(scratch, "0.25") for _ in range(3)]
    for request in admitted:
        restarted.reserve(request, "investigation")
    with pytest.raises(BudgetDenied, match="shared daily"):
        restarted.reserve(make_request(scratch, "0.01"), "investigation")
    with sessions() as db:
        assert db.get(InferenceBudgetState, 1).outstanding_usd == Decimal("1.00")
        assert db.get(InferenceBudgetReservation, key).state == ReservationState.UNRESOLVED
        assert db.get(ModelCallAttempt, no_send_key).outcome == "not_sent"

    evidence = VerifiedResolution(
        resolution_id=str(uuid4()),
        maintainer_id="synthetic-maintainer",
        reason_code="verified_charge",
        evidence_ref="fixture-receipt-1",
        charge_usd=Decimal("0.12"),
    )
    restarted.reconcile_verified(*key, evidence)
    with pytest.raises(BudgetDenied, match="not awaiting"):
        restarted.reconcile_verified(*key, evidence)
    with sessions() as db:
        resolved = db.get(InferenceBudgetReservation, key)
        assert (
            resolved.resolution_id == evidence.resolution_id and resolved.unresolved_at is not None
        )
        assert resolved.charge_usd == Decimal("0.12")
        assert db.get(InferenceBudgetDay, (1, opening + timedelta(days=1))).settled_usd == Decimal(
            "0.12"
        )
        assert db.get(InferenceBudgetDay, (1, now.date())).settled_usd == 0

    other = make_request(scratch, "0.01")
    other_key = (other.run_id, other.task_id)
    restarted.reserve(other, "synthesis")
    restarted.authorize_dispatch(*other_key)
    with pytest.raises(BudgetUnavailable, match="could not be confirmed"):
        restarted.reconcile_verified(*other_key, evidence)
    with sessions() as db:
        assert (
            db.get(InferenceBudgetReservation, other_key).state
            == ReservationState.DISPATCH_AUTHORIZED
        )
        assert db.get(InferenceBudgetState, 1).paused_at is None
    restarted.reconcile_verified(
        *other_key,
        evidence.model_copy(
            update={
                "resolution_id": str(uuid4()),
                "charge_usd": Decimal(0),
                "reason_code": "verified_non_charge",
                "evidence_ref": "fixture-non-charge-2",
            }
        ),
    )

    rated = admitted[0]
    rated_key = (rated.run_id, rated.task_id)
    restarted.authorize_dispatch(*rated_key)
    account_usage(sessions, rated, now, input_tokens=100)
    restarted.record_rated_result(*rated_key)
    with pytest.raises(BudgetDenied, match="no matching"):
        restarted.record_rated_result(*rated_key)
    restarted = BudgetReservations(sessions, SYNTHETIC_POLICY, model_settings())
    restarted.settle_received(*rated_key)
    with pytest.raises(BudgetDenied, match="no unsettled"):
        restarted.settle_received(*rated_key)
    with sessions() as db:
        assert db.get(AgentRun, rated.run_id).model_calls == 1
        assert db.get(InferenceBudgetDay, (1, now.date())).settled_usd == Decimal("0.10")

    database_failure = make_request(scratch, "0.01")
    with sessions.begin() as db:
        db.get(InferenceBudgetState, 1, with_for_update=True)
        with pytest.raises(BudgetUnavailable, match="could not be confirmed"):
            restarted.reserve(database_failure, "investigation")
    with sessions() as db:
        assert db.get(ModelCallAttempt, (database_failure.run_id, database_failure.task_id)) is None

    overage = make_request(scratch, "0.05")
    overage_key = (overage.run_id, overage.task_id)
    restarted.reserve(overage, "synthesis")
    restarted.authorize_dispatch(*overage_key)
    account_usage(sessions, overage, now, input_tokens=100)
    restarted.record_rated_result(*overage_key)
    with pytest.raises(BudgetDenied, match="paused"):
        restarted.authorize_dispatch(admitted[1].run_id, admitted[1].task_id)
    with sessions() as db:
        assert db.get(InferenceBudgetState, 1).outstanding_usd == Decimal("0.60")
    restarted.settle_received(*overage_key)
    with sessions() as db:
        assert db.get(InferenceBudgetState, 1).outstanding_usd == Decimal("0.50")
        assert db.get(InferenceBudgetDay, (1, now.date())).settled_usd == Decimal("0.20")
        assert db.get(InferenceBudgetReservation, overage_key).charge_usd == Decimal("0.10")
    with pytest.raises(BudgetDenied, match="paused"):
        restarted.reserve(make_request(scratch, "0.01"), "synthesis")
