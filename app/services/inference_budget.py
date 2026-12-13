from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from pydantic import ValidationError
from sqlalchemy import case, func, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.llm.usage import ProviderUsage
from app.models.agent_log import AgentRun, ToolCall
from app.models.enums import AgentRunStatus
from app.models.inference_budget import (
    InferenceBudgetDay,
    InferenceBudgetReservation,
    InferenceBudgetState,
    ReservationState,
)
from app.models.model_usage import ModelCallAttempt
from app.schemas.asset import AssetDetailsOutput
from app.schemas.inference_budget import (
    CANARY_ASSET_CODE,
    CANARY_SCOPE_PREFIX,
    CANARY_TOOL_NAME,
    STAGE_A_SCOPE_PREFIX,
    BudgetPolicy,
    ReservationRequest,
    SyntheticCanaryPermit,
    SyntheticStageAPermit,
    VerifiedResolution,
)
from app.schemas.model_usage import COUNTER_VERSION, PriceProfile, Purpose
from app.services.model_usage import settle_model_call, start_model_call

ZERO = Decimal(0)
SHARED_BUDGET_ID = 1
# Fixed fixture ceilings shared by all mock workers. This policy does not attest to Groq billing.
GROQ_MOCK_REQUESTS_PER_MINUTE = 30
GROQ_MOCK_TOKENS_PER_MINUTE = 8_000
GROQ_MOCK_REQUESTS_PER_DAY = 1_000
GROQ_MOCK_TOKENS_PER_DAY = 200_000


class BudgetUnavailable(RuntimeError):
    """Budget policy or trustworthy budget storage is unavailable."""


class BudgetDenied(RuntimeError):
    """A limit, pause or lifecycle check denied the requested transition."""


def _database_now(database: Session) -> datetime:
    return database.execute(select(func.clock_timestamp())).scalar_one().astimezone(UTC)


class BudgetReservations:
    """Internal PostgreSQL operations; there is no provider client or public entry point here."""

    def __init__(
        self,
        session_factory: Callable[[], Session],
        policy: BudgetPolicy | None,
        model_settings: Settings,
        *,
        canary_permit: SyntheticCanaryPermit | SyntheticStageAPermit | None = None,
    ) -> None:
        self.session_factory = session_factory
        self.policy = policy
        self.model_settings = model_settings
        self.canary_permit = canary_permit
        self._claimed_canary = False

    @contextmanager
    def _transaction(self) -> Iterator[tuple[Session, InferenceBudgetState]]:
        if self.policy is None:
            raise BudgetUnavailable("An explicit inference budget policy is required.")
        try:
            with self.session_factory() as database, database.begin():
                if database.get_bind().dialect.name != "postgresql":
                    raise BudgetUnavailable("Inference budgets require PostgreSQL.")
                database.execute(text("SET TRANSACTION ISOLATION LEVEL READ COMMITTED"))
                database.execute(text("SET LOCAL lock_timeout = '2s'"))
                database.execute(text("SET LOCAL statement_timeout = '5s'"))
                database.execute(text("SET LOCAL idle_in_transaction_session_timeout = '5s'"))
                database.execute(text("SET LOCAL synchronous_commit = on"))
                budget = database.get(InferenceBudgetState, SHARED_BUDGET_ID, with_for_update=True)
                if budget is None or budget.scope != self.policy.scope:
                    raise BudgetUnavailable(
                        "The configured spending scope has not been provisioned."
                    )
                if database.get(InferenceBudgetDay, (budget.id, budget.opening_utc_day)) is None:
                    raise BudgetUnavailable("The spending scope lacks verified opening accounting.")
                yield database, budget
        except SQLAlchemyError as error:
            raise BudgetUnavailable("The budget transaction could not be confirmed.") from error

    def _active_policy(self, budget: InferenceBudgetState) -> BudgetPolicy:
        policy = self.policy
        if policy is None or (
            budget.policy_version,
            budget.per_run_usd,
            budget.daily_usd,
            budget.lease_seconds,
        ) != (policy.version, policy.per_run_usd, policy.daily_usd, policy.lease_seconds):
            raise BudgetUnavailable("The active budget policy does not match this instance.")
        if budget.paused_at is not None:
            raise BudgetDenied("Inference budget admission is paused.")
        return policy

    def _canary_approval(self, budget: InferenceBudgetState, run_id: str, now: datetime) -> None:
        permit = self.canary_permit
        if isinstance(permit, SyntheticStageAPermit):
            if (
                permit.scope != budget.scope
                or permit.run_id != run_id
                or permit.evidence_reference() != budget.opening_evidence_ref
                or now.date() != budget.opening_utc_day
                or not permit.admits_at(now)
                or self.model_settings.app_env != "test"
                or self.model_settings.llm_provider != "groq"
                or self.model_settings.llm_model != permit.model
            ):
                raise BudgetDenied("Synthetic Stage A permit is missing, invalid or unavailable.")
            return
        if (
            permit is None
            or not permit.enabled
            or permit.scope != budget.scope
            or permit.run_id != run_id
            or permit.evidence_reference() != budget.opening_evidence_ref
            or now >= min(permit.expires_at, permit.quota_window_ends_at)
            or now.date() != budget.opening_utc_day
            or permit.available_requests < len(permit.stages)
            or permit.available_tokens < permit.combined_token_bound
            or self.model_settings.app_env != "test"
            or self.model_settings.llm_provider != "groq"
            or self.model_settings.llm_model != permit.model
        ):
            raise BudgetDenied("Synthetic canary permit is missing, invalid or unavailable.")

    def claim_canary_run(self, run: AgentRun) -> None:
        with self._transaction() as (database, budget):
            self._active_policy(budget)
            now = _database_now(database)
            self._canary_approval(budget, run.id, now)
            if database.scalar(select(AgentRun.id).limit(1)) is not None:
                raise BudgetDenied("The disposable canary run has already been claimed.")
            run.started_at = now
            database.add(run)
        self._claimed_canary = True

    def _check_canary_stage(
        self,
        database: Session,
        budget: InferenceBudgetState,
        request: ReservationRequest,
        purpose: Purpose,
        now: datetime,
        *,
        authorizing: bool = False,
    ) -> None:
        if (
            not budget.scope.startswith((CANARY_SCOPE_PREFIX, STAGE_A_SCOPE_PREFIX))
            and self.canary_permit is None
        ):
            return
        self._canary_approval(budget, request.run_id, now)
        permit = self.canary_permit
        if (
            not self._claimed_canary
            or purpose
            not in ((permit.stage,) if isinstance(permit, SyntheticStageAPermit) else permit.stages)
            or request.input_token_bound != permit.input_token_bound
            or request.output_token_cap != permit.output_token_cap
        ):
            raise BudgetDenied("Canary stage does not match its claimed authorization.")
        attempts = database.scalars(
            select(ModelCallAttempt).where(ModelCallAttempt.run_id == request.run_id)
        ).all()
        same_stage = [attempt.task_id for attempt in attempts if attempt.purpose == purpose]
        if same_stage != ([request.task_id] if authorizing else []):
            raise BudgetDenied("Canary stage already consumed or missing.")
        if purpose == "synthesis":
            self._require_canary_investigation(database, request.run_id, attempts)

    def _require_canary_investigation(
        self, database: Session, run_id: str, attempts: list[ModelCallAttempt]
    ) -> None:
        first = [attempt for attempt in attempts if attempt.purpose == "investigation"]
        if len(first) != 1:
            raise BudgetDenied("Canary synthesis requires a verified investigation.")
        attempt = first[0]
        hold = database.get(InferenceBudgetReservation, (run_id, attempt.task_id))
        tools = database.scalars(select(ToolCall).where(ToolCall.run_id == run_id)).all()
        if (
            hold is None
            or hold.state != ReservationState.SETTLED
            or hold.resolution_id is not None
            or hold.result_at is None
            or attempt.outcome != "returned"
            or self._rated_amount(attempt, hold) != hold.charge_usd
            or attempt.input_tokens is None
            or attempt.output_tokens is None
            or attempt.total_tokens != attempt.input_tokens + attempt.output_tokens
            or len(tools) != 1
        ):
            raise BudgetDenied("Canary synthesis requires a verified investigation.")
        tool = tools[0]
        if (
            tool.tool_name != CANARY_TOOL_NAME
            or tool.status != "succeeded"
            or tool.is_state_changing
            or tool.approval_id is not None
            or tool.arguments_json != {"asset_code": CANARY_ASSET_CODE}
        ):
            raise BudgetDenied("Canary synthesis requires a verified tool result.")
        try:
            result = AssetDetailsOutput.model_validate(tool.result_json)
        except ValidationError:
            raise BudgetDenied("Canary synthesis requires a verified tool result.") from None
        if result.asset_code != CANARY_ASSET_CODE:
            raise BudgetDenied("Canary synthesis requires a verified tool result.")

    @staticmethod
    def _day(
        database: Session, budget: InferenceBudgetState, utc_day: date, *, create: bool = False
    ) -> InferenceBudgetDay:
        day = database.get(InferenceBudgetDay, (budget.id, utc_day), with_for_update=True)
        if day is not None:
            return day
        if not create or utc_day <= budget.opening_utc_day:
            raise BudgetUnavailable("The attributed UTC budget day is unavailable.")
        day = InferenceBudgetDay(budget_id=budget.id, utc_day=utc_day, settled_usd=ZERO)
        database.add(day)
        database.flush()
        return day

    @staticmethod
    def _run(database: Session, run_id: str) -> AgentRun:
        # NO KEY UPDATE serializes run changes without conflicting with foreign-key checks.
        run = database.get(AgentRun, run_id, with_for_update={"key_share": True})
        if (
            run is None
            or run.owner_id is None
            or run.usage_accounting_version != COUNTER_VERSION
            or run.checkpoint_backend != "postgres"
            or run.thread_id != run.id
        ):
            raise BudgetDenied("The run is not eligible for budgeted inference.")
        return run

    @contextmanager
    def _locked_reservation(
        self,
        run_id: str,
        task_id: str,
    ) -> Iterator[
        tuple[
            Session, InferenceBudgetState, InferenceBudgetDay, AgentRun, InferenceBudgetReservation
        ]
    ]:
        with self._transaction() as (database, budget):
            key = (run_id, task_id)
            # The shared lock already serializes reservation mutations in this scope.
            utc_day = database.scalar(
                select(InferenceBudgetReservation.utc_day).where(
                    InferenceBudgetReservation.run_id == run_id,
                    InferenceBudgetReservation.task_id == task_id,
                    InferenceBudgetReservation.budget_id == budget.id,
                )
            )
            if utc_day is None:
                raise BudgetDenied("The model task has no reservation in this spending scope.")
            day = self._day(database, budget, utc_day)
            run = self._run(database, run_id)
            reservation = database.get(InferenceBudgetReservation, key, with_for_update=True)
            if reservation is None:
                raise BudgetUnavailable("The budget reservation became unavailable.")
            yield database, budget, day, run, reservation

    def reserve(self, request: ReservationRequest, purpose: Purpose) -> None:
        with self._transaction() as (database, budget):
            policy = self._active_policy(budget)
            utc_day = _database_now(database).date()
            day = self._day(database, budget, utc_day, create=True)
            run = self._run(database, request.run_id)
            now = _database_now(database)
            if now.date() != utc_day:
                raise BudgetDenied("The budget day changed before reservation.")
            if run.status != AgentRunStatus.RUNNING:
                raise BudgetDenied("Only a running investigation can reserve inference.")
            self._check_canary_stage(database, budget, request, purpose, now)
            if database.get(ModelCallAttempt, (run.id, request.task_id)) is not None:
                raise BudgetDenied("The model task was already attempted or reserved.")

            reservation = InferenceBudgetReservation
            run_exposure = database.scalar(
                select(
                    func.coalesce(
                        func.sum(
                            case(
                                (
                                    reservation.state == ReservationState.SETTLED,
                                    reservation.charge_usd,
                                ),
                                (reservation.state == ReservationState.CANCELLED, ZERO),
                                else_=func.greatest(
                                    reservation.reserved_usd, reservation.charge_usd
                                ),
                            )
                        ),
                        ZERO,
                    )
                ).where(reservation.run_id == run.id, reservation.budget_id == budget.id)
            )
            if run_exposure + request.amount_usd > policy.per_run_usd:
                raise BudgetDenied("The per-run inference ceiling would be exceeded.")
            if day.settled_usd + budget.outstanding_usd + request.amount_usd > policy.daily_usd:
                raise BudgetDenied("The shared daily inference ceiling would be exceeded.")
            if not start_model_call(
                database,
                run.id,
                request.task_id,
                purpose,
                self.model_settings,
                now,
            ):
                raise BudgetDenied("The model task was already attempted or reserved.")
            database.add(
                InferenceBudgetReservation(
                    run_id=run.id,
                    task_id=request.task_id,
                    budget_id=budget.id,
                    utc_day=utc_day,
                    policy_version=policy.version,
                    profile_version=request.profile_version,
                    state=ReservationState.RESERVED,
                    reserved_usd=request.amount_usd,
                    input_token_bound=request.input_token_bound,
                    output_token_cap=request.output_token_cap,
                    created_at=now,
                    expires_at=now + timedelta(seconds=policy.lease_seconds),
                )
            )
            budget.outstanding_usd += request.amount_usd

    def authorize_dispatch(
        self,
        run_id: str,
        task_id: str,
        *,
        request: ReservationRequest | None = None,
        pricing_window: tuple[date, date] | None = None,
        run_deadline_seconds: int | None = None,
    ) -> None:
        """Return only after the one-use dispatch transition commits."""
        with self._locked_reservation(run_id, task_id) as (database, budget, _, run, reservation):
            policy = self._active_policy(budget)
            now = _database_now(database)
            if (
                budget.scope.startswith((CANARY_SCOPE_PREFIX, STAGE_A_SCOPE_PREFIX))
                or self.canary_permit is not None
            ):
                attempt = database.get(ModelCallAttempt, (run_id, task_id))
                if request is None or attempt is None:
                    raise BudgetDenied("Canary dispatch requires the exact stage reservation.")
                self._check_canary_stage(
                    database, budget, request, attempt.purpose, now, authorizing=True
                )
            if (
                reservation.state != ReservationState.RESERVED
                or reservation.policy_version != policy.version
                or reservation.utc_day != now.date()
                or reservation.expires_at <= now
                or run.status != AgentRunStatus.RUNNING
                or (
                    run_deadline_seconds is not None
                    and now >= run.started_at + timedelta(seconds=run_deadline_seconds)
                )
                or (
                    pricing_window is not None
                    and not pricing_window[0] <= now.date() <= pricing_window[1]
                )
                or (
                    request is not None
                    and (
                        request.run_id,
                        request.task_id,
                        request.profile_version,
                        request.amount_usd,
                        request.input_token_bound,
                        request.output_token_cap,
                    )
                    != (
                        reservation.run_id,
                        reservation.task_id,
                        reservation.profile_version,
                        reservation.reserved_usd,
                        reservation.input_token_bound,
                        reservation.output_token_cap,
                    )
                )
            ):
                raise BudgetDenied("The reservation cannot authorize dispatch.")
            quota_denied = (
                self.model_settings.llm_provider == "groq"
                and self._groq_mock_quota_exceeded(database, reservation, now)
            )
            if quota_denied:
                self._cancel_unsent(database, budget, reservation, now)
            else:
                reservation.state = ReservationState.DISPATCH_AUTHORIZED
                reservation.dispatch_at = now
        if quota_denied:
            raise BudgetDenied("The Groq fixture quota would be exceeded.")

    @staticmethod
    def _groq_mock_quota_exceeded(
        database: Session, reservation: InferenceBudgetReservation, now: datetime
    ) -> bool:
        # The same PostgreSQL scope lock protects the check and dispatch timestamp. Count
        # full reserved tokens for every authorized send, including uncertain outcomes.
        entry = InferenceBudgetReservation
        minute = now - timedelta(minutes=1)
        day = now.replace(hour=0, minute=0, second=0, microsecond=0)
        tokens = entry.input_token_bound + entry.output_token_cap
        minute_count, minute_tokens, day_count, day_tokens = database.execute(
            select(
                func.count().filter(entry.dispatch_at >= minute),
                func.coalesce(func.sum(tokens).filter(entry.dispatch_at >= minute), 0),
                func.count().filter(entry.dispatch_at >= day),
                func.coalesce(func.sum(tokens).filter(entry.dispatch_at >= day), 0),
            )
            .select_from(entry)
            .join(
                ModelCallAttempt,
                (ModelCallAttempt.run_id == entry.run_id)
                & (ModelCallAttempt.task_id == entry.task_id),
            )
            .where(
                entry.budget_id == reservation.budget_id,
                entry.dispatch_at >= min(minute, day),
                ModelCallAttempt.provider == "groq",
            )
        ).one()
        requested = reservation.input_token_bound + reservation.output_token_cap
        return (
            minute_count >= GROQ_MOCK_REQUESTS_PER_MINUTE
            or minute_tokens + requested > GROQ_MOCK_TOKENS_PER_MINUTE
            or day_count >= GROQ_MOCK_REQUESTS_PER_DAY
            or day_tokens + requested > GROQ_MOCK_TOKENS_PER_DAY
        )

    def cancel_expired_unsent(self, run_id: str, task_id: str) -> None:
        with self._locked_reservation(run_id, task_id) as (database, budget, _, _, reservation):
            now = _database_now(database)
            if reservation.state == ReservationState.CANCELLED:
                return
            if reservation.state != ReservationState.RESERVED or (
                reservation.expires_at > now and reservation.utc_day >= now.date()
            ):
                raise BudgetDenied(
                    "Only unspent reservations past their lease or budget day may be cancelled."
                )
            self._cancel_unsent(database, budget, reservation, now)

    def _cancel_unsent(
        self,
        database: Session,
        budget: InferenceBudgetState,
        reservation: InferenceBudgetReservation,
        now: datetime,
    ) -> None:
        if (
            reservation.state != ReservationState.RESERVED
            or reservation.dispatch_at is not None
            or not settle_model_call(
                database,
                reservation.run_id,
                reservation.task_id,
                [],
                returned=False,
                settings=self.model_settings,
                started_at=reservation.created_at,
            )
        ):
            raise BudgetDenied("The linked attempt could not be confirmed as unsent.")
        reservation.state = ReservationState.CANCELLED
        reservation.closed_at = now
        budget.outstanding_usd -= reservation.reserved_usd

    def mark_unresolved(self, run_id: str, task_id: str) -> None:
        with self._locked_reservation(run_id, task_id) as (database, _, _, _, reservation):
            if reservation.state != ReservationState.DISPATCH_AUTHORIZED:
                raise BudgetDenied("Only a dispatch-authorized reservation can become unresolved.")
            reservation.state = ReservationState.UNRESOLVED
            reservation.unresolved_at = _database_now(database)

    def record_rated_result(self, run_id: str, task_id: str) -> None:
        with self._locked_reservation(run_id, task_id) as (database, budget, _, _, reservation):
            attempt = database.get(ModelCallAttempt, (run_id, task_id))
            amount = self._rated_amount(attempt, reservation)
            if (
                reservation.state
                not in {
                    ReservationState.DISPATCH_AUTHORIZED,
                    ReservationState.UNRESOLVED,
                }
                or amount is None
            ):
                raise BudgetDenied("The linked attempt has no matching, fully rated result.")
            self._record_charge(budget, reservation, amount, _database_now(database))

    def settle_received(self, run_id: str, task_id: str) -> None:
        with self._locked_reservation(run_id, task_id) as (database, budget, day, _, reservation):
            amount = reservation.charge_usd
            if reservation.state != ReservationState.RESULT_RECEIVED or amount is None:
                raise BudgetDenied("The reservation has no unsettled rated result.")
            self._settle_charge(budget, day, reservation, amount, _database_now(database))

    @staticmethod
    def _rated_amount(
        attempt: ModelCallAttempt | None,
        reservation: InferenceBudgetReservation,
    ) -> Decimal | None:
        if (
            attempt is None
            or (attempt.provider == "groq" and attempt.outcome != "returned")
            or attempt.provider_attempts != 1
            or attempt.usage_status != "complete"
            or attempt.cost_status != "estimated"
            or attempt.estimated_cost_usd is None
            or attempt.estimated_cost_usd < ZERO
            or not attempt.observations
            or len(attempt.observations) != 1
            or attempt.observations[0].get("price_version") != reservation.profile_version
        ):
            return None
        return attempt.estimated_cost_usd

    @staticmethod
    def _record_charge(budget, reservation, amount: Decimal, now: datetime) -> None:
        reservation.state = ReservationState.RESULT_RECEIVED
        reservation.result_at = now
        reservation.charge_usd = amount
        if amount > reservation.reserved_usd:
            budget.paused_at = budget.paused_at or now
            budget.outstanding_usd += amount - reservation.reserved_usd

    @staticmethod
    def _settle_charge(budget, day, reservation, amount: Decimal, now: datetime) -> None:
        day.settled_usd += amount
        budget.outstanding_usd -= max(reservation.reserved_usd, amount)
        reservation.state = ReservationState.SETTLED
        reservation.closed_at = now

    def complete_dispatch(
        self,
        run_id: str,
        task_id: str,
        observations: list[ProviderUsage],
        *,
        returned: bool,
        price: PriceProfile,
    ) -> bool:
        """Commit usage and the budget consequence; flag uncertainty or a bound breach."""
        with self._locked_reservation(run_id, task_id) as (database, budget, day, _, reservation):
            if (
                reservation.state != ReservationState.DISPATCH_AUTHORIZED
                or price.version != reservation.profile_version
                or len(observations) != 1
            ):
                raise BudgetDenied("The dispatched task cannot be settled with this observation.")
            if price.provider == "groq" and not returned:
                # Preserve the send, but discard usage if response validation or SDK parsing failed.
                observations = [ProviderUsage()]
            pricing = self.model_settings.model_copy(update={"llm_price_profiles": [price]})
            if not settle_model_call(
                database,
                run_id,
                task_id,
                observations,
                returned=returned,
                settings=pricing,
                started_at=reservation.created_at,
            ):
                raise BudgetDenied("The linked model attempt was already settled.")
            usage = observations[0]
            breach = (
                (usage.model is not None and usage.model != price.model)
                or (usage.tier is not None and usage.tier != price.tier)
                or (
                    usage.input_tokens is not None
                    and usage.input_tokens > reservation.input_token_bound
                )
                or (
                    usage.output_tokens is not None
                    and usage.output_tokens > reservation.output_token_cap
                )
            )
            now = _database_now(database)
            if breach:
                budget.paused_at = budget.paused_at or now
            amount = self._rated_amount(
                database.get(ModelCallAttempt, (run_id, task_id)), reservation
            )
            if amount is None:
                reservation.state = ReservationState.UNRESOLVED
                reservation.unresolved_at = now
                return True
            self._record_charge(budget, reservation, amount, now)
            self._settle_charge(budget, day, reservation, amount, now)
            return breach or amount > reservation.reserved_usd

    def reconcile_verified(self, run_id: str, task_id: str, evidence: VerifiedResolution) -> None:
        """Record a separately verified charge or non-charge without re-rating M5.1 usage."""
        with self._locked_reservation(run_id, task_id) as (database, budget, day, _, reservation):
            if reservation.state not in {
                ReservationState.DISPATCH_AUTHORIZED,
                ReservationState.UNRESOLVED,
            }:
                raise BudgetDenied("The linked liability is not awaiting evidence.")
            now = _database_now(database)
            if evidence.charge_usd > reservation.reserved_usd:
                budget.paused_at = budget.paused_at or now
            day.settled_usd += evidence.charge_usd
            budget.outstanding_usd -= reservation.reserved_usd
            reservation.charge_usd = evidence.charge_usd
            reservation.state = ReservationState.SETTLED
            reservation.closed_at = now
            reservation.resolution_id = evidence.resolution_id
            reservation.maintainer_id = evidence.maintainer_id
            reservation.evidence_ref = evidence.evidence_ref
            reservation.reason_code = evidence.reason_code
