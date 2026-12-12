from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.model_usage import Provider

UsdAmount = Annotated[str, Field(pattern=r"^(?:0|[1-9][0-9]*)\.[0-9]{12}$")]
Count = Annotated[int, Field(ge=0)]
BudgetState = Literal[
    "not_recorded", "reserved", "in_progress", "unresolved", "settled", "not_sent"
]


class RunBudgetUsage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    state: BudgetState = "not_recorded"
    held_usd: UsdAmount | None = None
    unresolved_usd: UsdAmount | None = None
    overage: bool | None = None


class RunUsage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    accounting_state: Literal["legacy", "no_calls", "complete", "partial", "unknown"]
    provider: Provider | None = None
    model: str | None = Field(
        default=None, max_length=200, pattern=r"^(?:[a-zA-Z0-9_.:-]+|openai/gpt-oss-20b)$"
    )
    observed_model_calls: Count | None = None
    observed_input_tokens: Count | None = None
    observed_output_tokens: Count | None = None
    observed_total_tokens: Count | None = None
    cost_state: Literal["estimated", "unpriced", "unknown", "not_applicable"] = "unknown"
    estimated_cost_usd: UsdAmount | None = None
    budget: RunBudgetUsage = Field(default_factory=RunBudgetUsage)
