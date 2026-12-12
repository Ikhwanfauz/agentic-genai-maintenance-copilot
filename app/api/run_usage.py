from collections.abc import Iterable, Sequence
from decimal import Decimal
from typing import Literal, cast

from sqlalchemy import Row, String, and_, case, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.auth import visible_run_conditions
from app.llm.groq_wire import GROQ_MODEL
from app.models.agent_log import AgentRun
from app.models.enums import AgentRunStatus
from app.models.inference_budget import InferenceBudgetReservation, ReservationState
from app.models.model_usage import ModelCallAttempt
from app.models.principal import Principal
from app.schemas.model_usage import COUNTER_VERSION, Provider
from app.schemas.run_usage import BudgetState, RunBudgetUsage, RunUsage

_TERMINAL = {AgentRunStatus.COMPLETED, AgentRunStatus.ABSTAINED, AgentRunStatus.FAILED}
_POSSIBLY_SENT = {ReservationState.DISPATCH_AUTHORIZED, ReservationState.UNRESOLVED}
_UNSENT = {ReservationState.RESERVED, ReservationState.CANCELLED}


def _sum_known(values: Iterable[int | None]) -> int | None:
    known = [value for value in values if value is not None]
    return sum(known) if known else None


def _consistent_identity(values: Iterable[str | None]) -> str | None:
    distinct = set(values)
    return distinct.pop() if len(distinct) == 1 else None


def _budget_usage(rows: Sequence[Row]) -> RunBudgetUsage:
    reservations = [row for row in rows if row.reservation_state is not None]
    if not reservations:
        return RunBudgetUsage()

    states = {row.reservation_state for row in reservations}
    state: BudgetState
    if ReservationState.UNRESOLVED in states:
        state = "unresolved"
    elif states & {ReservationState.DISPATCH_AUTHORIZED, ReservationState.RESULT_RECEIVED}:
        state = "in_progress"
    elif ReservationState.RESERVED in states:
        state = "reserved"
    elif ReservationState.SETTLED in states:
        state = "settled"
    else:
        state = "not_sent"

    held = Decimal(0)
    unresolved = Decimal(0)
    overages = []
    for row in reservations:
        if row.charge_usd is not None:
            overages.append(row.charge_usd > row.reserved_usd)
        if row.reservation_state == ReservationState.RESULT_RECEIVED:
            held += max(row.reserved_usd, row.charge_usd)
        elif row.reservation_state in _POSSIBLY_SENT:
            held += row.reserved_usd
            unresolved += row.reserved_usd
        elif row.reservation_state == ReservationState.RESERVED:
            held += row.reserved_usd

    return RunBudgetUsage(
        state=state,
        held_usd=format(held, ".12f"),
        unresolved_usd=format(unresolved, ".12f"),
        overage=any(overages) if overages else None,
    )


def _projection(rows: Sequence[Row]) -> RunUsage:
    run = rows[0]
    if run.usage_accounting_version != COUNTER_VERSION:
        return RunUsage(accounting_state="legacy")

    budget = _budget_usage(rows)
    possible = [
        row
        for row in rows
        if row.outcome is not None
        and (
            (row.provider_attempts or 0) > 0
            or row.reservation_state in _POSSIBLY_SENT
            or (row.outcome != "not_sent" and row.reservation_state not in _UNSENT)
        )
    ]
    if not possible:
        if run.run_status in _TERMINAL and budget.state != "reserved":
            return RunUsage(
                accounting_state="no_calls",
                observed_model_calls=0,
                cost_state="not_applicable",
                budget=budget,
            )
        return RunUsage(accounting_state="unknown", budget=budget)

    observed = [row for row in possible if (row.provider_attempts or 0) > 0]
    input_tokens = _sum_known(row.input_tokens for row in observed)
    output_tokens = _sum_known(row.output_tokens for row in observed)
    total_tokens = _sum_known(row.total_tokens for row in observed)
    complete = len(observed) == len(possible) and all(
        row.usage_status == "complete" for row in observed
    )
    accounting_state: Literal["complete", "partial", "unknown"] = "unknown"
    if complete:
        accounting_state = "complete"
    elif any(value is not None for value in (input_tokens, output_tokens, total_tokens)):
        accounting_state = "partial"

    cost_state: Literal["estimated", "unpriced", "unknown"] = "unknown"
    estimated_cost = None
    if complete and not any(row.reservation_state in _POSSIBLY_SENT for row in possible):
        if all(
            row.cost_status == "estimated" and row.estimated_cost_usd is not None
            for row in possible
        ):
            cost_state = "estimated"
            estimated_cost = format(
                sum((row.estimated_cost_usd for row in possible), Decimal(0)), ".12f"
            )
        elif all(row.cost_status in {"estimated", "unpriced"} for row in possible):
            cost_state = "unpriced"

    provider = _consistent_identity(row.provider for row in possible)
    model = _consistent_identity(row.reported_model for row in possible)
    if (provider == "groq" and model != GROQ_MODEL) or (model == GROQ_MODEL and provider != "groq"):
        model = None
    return RunUsage(
        accounting_state=accounting_state,
        provider=cast(Provider, provider)
        if provider in {"openai", "azure_openai", "groq"}
        else None,
        model=model,
        observed_model_calls=len(observed) if observed else None,
        observed_input_tokens=input_tokens,
        observed_output_tokens=output_tokens,
        observed_total_tokens=total_tokens,
        cost_state=cost_state,
        estimated_cost_usd=estimated_cost,
        budget=budget,
    )


def read_run_usage(database: Session, run_id: str, principal: Principal) -> RunUsage | None:
    attempt = ModelCallAttempt
    reserve = InferenceBudgetReservation
    reported_model = attempt.observations[0]["model"].as_string()
    statement = (
        select(
            AgentRun.usage_accounting_version,
            AgentRun.status.cast(String).label("run_status"),
            attempt.provider,
            case(
                (
                    and_(
                        attempt.provider_attempts == 1,
                        reported_model.is_distinct_from(attempt.deployment),
                    ),
                    reported_model,
                ),
            ).label("reported_model"),
            attempt.outcome,
            attempt.provider_attempts,
            attempt.usage_status,
            attempt.input_tokens,
            attempt.output_tokens,
            attempt.total_tokens,
            attempt.cost_status,
            attempt.estimated_cost_usd,
            reserve.state.label("reservation_state"),
            reserve.reserved_usd,
            reserve.charge_usd,
        )
        .select_from(AgentRun)
        .outerjoin(
            attempt,
            and_(
                attempt.run_id == AgentRun.id, AgentRun.usage_accounting_version == COUNTER_VERSION
            ),
        )
        .outerjoin(
            reserve, and_(reserve.run_id == attempt.run_id, reserve.task_id == attempt.task_id)
        )
        .where(
            AgentRun.id == run_id,
            AgentRun.owner_id == principal.id,
            *visible_run_conditions(principal),
        )
    )
    try:
        # Keep the existing detail usable even if this optional read fails in PostgreSQL.
        with database.begin_nested():
            rows = database.execute(statement).all()
    except SQLAlchemyError:
        return None
    return _projection(rows) if rows else None
