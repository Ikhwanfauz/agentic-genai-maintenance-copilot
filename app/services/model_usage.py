from collections.abc import Callable
from dataclasses import asdict
from datetime import datetime
from decimal import Decimal
from typing import Literal

from langchain_core.messages import BaseMessage
from langchain_core.runnables import Runnable
from langgraph.runtime import get_runtime
from sqlalchemy import update
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.llm.usage import ProviderUsage, captured_usage, estimate_cost
from app.models.agent_log import AgentRun
from app.models.common import utc_now
from app.models.model_usage import ModelCallAttempt
from app.schemas.model_usage import Purpose

ModelInvoker = Callable[[str, Purpose, Runnable, list[BaseMessage]], object]


def start_model_call(
    database: Session,
    run_id: str,
    task_id: str,
    purpose: Purpose,
    settings: Settings,
    started_at: datetime,
) -> bool:
    dialect = database.get_bind().dialect.name
    if dialect not in {"postgresql", "sqlite"}:
        raise RuntimeError("The database cannot guarantee model-call accounting.")
    insert = postgres_insert if dialect == "postgresql" else sqlite_insert
    azure = settings.llm_provider == "azure_openai"
    result = database.execute(
        insert(ModelCallAttempt)
        .values(
            run_id=run_id,
            task_id=task_id,
            purpose=purpose,
            provider=settings.llm_provider,
            configured_model=settings.azure_openai_deployment if azure else settings.llm_model,
            deployment=settings.azure_openai_deployment if azure else None,
            billing_region=settings.azure_openai_billing_region if azure else None,
            billing_sku=settings.azure_openai_billing_sku if azure else None,
            outcome="started",
            usage_status="unknown",
            cost_status="unknown",
            started_at=started_at,
        )
        .on_conflict_do_nothing(index_elements=["run_id", "task_id"])
        .returning(ModelCallAttempt.task_id)
    ).scalar_one_or_none()
    return result is not None


def _subtotal(values: list[int | None]) -> int | None:
    known = [value for value in values if value is not None]
    return sum(known) if known else None


def settle_model_call(
    database: Session,
    run_id: str,
    task_id: str,
    observations: list[ProviderUsage],
    *,
    returned: bool,
    settings: Settings,
    started_at: datetime,
) -> bool:
    input_tokens = _subtotal([usage.input_tokens for usage in observations])
    output_tokens = _subtotal([usage.output_tokens for usage in observations])
    total_tokens = _subtotal([usage.total_tokens for usage in observations])
    outcome: Literal["not_sent", "returned", "uncertain"]
    cost: Decimal | None = None
    details = []
    cost_status = "unknown"
    if not observations:
        outcome, usage_status = "not_sent", "not_sent"
        cost_status = "not_sent"
    else:
        outcome = "returned" if returned else "uncertain"
        prices = [
            estimate_cost(usage, settings.llm_price_profiles, settings, started_at.date())
            for usage in observations
        ]
        for usage, (estimate, version) in zip(observations, prices, strict=True):
            details.append(
                {
                    **asdict(usage),
                    "price_version": version,
                    "estimated_cost_usd": str(estimate) if estimate is not None else None,
                }
            )
        if all(usage.complete for usage in observations):
            usage_status = "complete"
            cost_status = "unpriced"
            estimates = [estimate for estimate, _ in prices if estimate is not None]
            if len(estimates) == len(observations):
                cost = sum(estimates, Decimal(0))
                cost_status = "estimated"
        elif any(value is not None for value in (input_tokens, output_tokens, total_tokens)):
            usage_status = "partial"
        else:
            usage_status = "unknown"

    settled = database.execute(
        update(ModelCallAttempt)
        .where(
            ModelCallAttempt.run_id == run_id,
            ModelCallAttempt.task_id == task_id,
            ModelCallAttempt.outcome == "started",
        )
        .values(
            outcome=outcome,
            usage_status=usage_status,
            cost_status=cost_status,
            provider_attempts=len(observations),
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            total_tokens=total_tokens,
            observations=details,
            estimated_cost_usd=cost,
            settled_at=utc_now(),
        )
        .returning(ModelCallAttempt.run_id)
    ).scalar_one_or_none()
    if settled is None:
        return False
    if observations:
        database.execute(
            update(AgentRun)
            .where(AgentRun.id == run_id)
            .values(
                model_calls=AgentRun.model_calls + 1,
                prompt_tokens=AgentRun.prompt_tokens + (input_tokens or 0),
                completion_tokens=AgentRun.completion_tokens + (output_tokens or 0),
                total_tokens=AgentRun.total_tokens + (total_tokens or 0),
            )
        )
    return True


def create_model_invoker(
    session_factory: Callable[[], Session], settings: Settings
) -> ModelInvoker:
    def invoke(
        run_id: str, purpose: Purpose, model: Runnable, messages: list[BaseMessage]
    ) -> object:
        execution = get_runtime().execution_info
        if execution is None or not execution.task_id:
            raise RuntimeError("Model inference is missing a durable graph task identity.")
        task_id = execution.task_id
        started_at = utc_now()
        with session_factory() as database, database.begin():
            if not start_model_call(database, run_id, task_id, purpose, settings, started_at):
                raise RuntimeError(
                    "This model task was already attempted. Its request was not repeated."
                )

        observations: list[ProviderUsage] = []
        token = captured_usage.set(observations)

        def settle(*, returned: bool) -> None:
            with session_factory() as database, database.begin():
                if not settle_model_call(
                    database,
                    run_id,
                    task_id,
                    observations,
                    returned=returned,
                    settings=settings,
                    started_at=started_at,
                ):
                    raise RuntimeError("Model-call accounting could not be settled.")

        try:
            result = model.invoke(messages)
        except Exception as error:
            try:
                settle(returned=False)
            except Exception:
                error.add_note(
                    "Model-call settlement failed and the original attempt remains unresolved."
                )
            raise
        else:
            settle(returned=True)
            return result
        finally:
            captured_usage.reset(token)

    return invoke
