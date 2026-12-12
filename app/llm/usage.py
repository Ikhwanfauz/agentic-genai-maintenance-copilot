from contextvars import ContextVar
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any

import httpx

from app.core.config import Settings
from app.schemas.model_usage import COST_QUANTUM, PriceProfile

MAX_PROVIDER_TOKENS = 10_000_000
MILLION = Decimal(1_000_000)


def _count(value: object) -> int | None:
    if type(value) is int and 0 <= value <= MAX_PROVIDER_TOKENS:
        return value
    return None


def _identity(value: object, limit: int, *, punctuation: str = "-_.:") -> str | None:
    if isinstance(value, str) and 0 < len(value) <= limit and value.isascii():
        if all(character.isalnum() or character in punctuation for character in value):
            return value
    return None


def _record(value: object) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


@dataclass(frozen=True)
class ProviderUsage:
    model: str | None = None
    tier: str | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None
    cache_read: int | None = None
    cache_write: int | None = None
    reasoning: int | None = None
    unsupported_details: bool = False

    @property
    def complete(self) -> bool:
        return all(
            count is not None
            for count in (self.input_tokens, self.output_tokens, self.total_tokens)
        )


def read_provider_usage(body: object, *, groq: bool = False) -> ProviderUsage:
    response = _record(body)
    usage = _record(response.get("usage"))
    input_name = (
        "input_tokens" if "input_tokens" in usage or "output_tokens" in usage else "prompt_tokens"
    )
    output_name = "output_tokens" if input_name == "input_tokens" else "completion_tokens"
    raw_input_details = usage.get(f"{input_name}_details")
    raw_output_details = usage.get(f"{output_name}_details")
    input_details = _record(raw_input_details)
    output_details = _record(raw_output_details)
    input_tokens = _count(usage.get(input_name))
    output_tokens = _count(usage.get(output_name))
    total_tokens = _count(usage.get("total_tokens"))
    if input_tokens is not None and output_tokens is not None:
        if total_tokens != input_tokens + output_tokens:
            total_tokens = None
    unsupported_details = any(
        detail is not None and not isinstance(detail, dict)
        for detail in (raw_input_details, raw_output_details)
    ) or any(
        value is not None and (_count(value) is None or (key not in known and value != 0))
        for details, known in (
            (input_details, {"cached_tokens", "cache_write_tokens"}),
            (output_details, {"reasoning_tokens"}),
        )
        for key, value in details.items()
    )
    return ProviderUsage(
        model=_identity(response.get("model"), 200, punctuation="-_.:/" if groq else "-_.:"),
        tier=_identity(response.get("service_tier"), 100),
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        total_tokens=total_tokens,
        cache_read=_count(input_details.get("cached_tokens")),
        cache_write=_count(input_details.get("cache_write_tokens")),
        reasoning=_count(output_details.get("reasoning_tokens")),
        unsupported_details=unsupported_details,
    )


captured_usage: ContextVar[list[ProviderUsage] | None] = ContextVar(
    "captured_model_usage", default=None
)


def capture_request(request: httpx.Request) -> None:
    observations = captured_usage.get()
    if observations is None:
        raise RuntimeError("Model request is missing its accounting context.")
    request.extensions["model_usage_index"] = len(observations)
    observations.append(ProviderUsage())


def capture_response(response: httpx.Response) -> None:
    observations = captured_usage.get()
    index = response.request.extensions.get("model_usage_index")
    if observations is None or not isinstance(index, int):
        return
    if "application/json" not in response.headers.get("content-type", "").lower():
        return
    response.read()
    try:
        observations[index] = read_provider_usage(
            response.json(), groq=response.request.extensions.get("model_usage_provider") == "groq"
        )
    except ValueError:
        # The SDK still receives the original response and handles its parsing error.
        pass


def estimate_cost(
    usage: ProviderUsage,
    profiles: list[PriceProfile],
    settings: Settings,
    on_date: date,
) -> tuple[Decimal | None, str | None]:
    if not usage.complete or usage.unsupported_details:
        return None, None
    azure = settings.llm_provider == "azure_openai"
    scope = (
        (
            settings.azure_openai_deployment,
            settings.azure_openai_billing_region,
            settings.azure_openai_billing_sku,
        )
        if azure
        else (None, None, None)
    )
    matches = [
        profile
        for profile in profiles
        if profile.provider == settings.llm_provider
        and profile.model == usage.model
        and profile.tier == usage.tier
        and profile.effective_on <= on_date
        and (profile.deployment, profile.region, profile.sku) == scope
    ]
    if not matches:
        return None, None
    latest = max(profile.effective_on for profile in matches)
    current = [profile for profile in matches if profile.effective_on == latest]
    if len(current) != 1:
        return None, None
    profile = current[0]
    assert usage.input_tokens is not None and usage.output_tokens is not None
    if usage.reasoning is not None and usage.reasoning > usage.output_tokens:
        return None, None
    read_rate = profile.cache_read_usd_per_million
    write_rate = profile.cache_write_usd_per_million
    write_surcharge = profile.cache_write_mode == "surcharge"
    neutral_write_rate = Decimal(0) if write_surcharge else profile.input_usd_per_million
    if usage.input_tokens and (
        (usage.cache_read is None and read_rate not in (None, profile.input_usd_per_million))
        or (usage.cache_write is None and write_rate not in (None, neutral_write_rate))
    ):
        return None, None
    cache_read, cache_write = usage.cache_read or 0, usage.cache_write or 0
    if (
        cache_read + cache_write > usage.input_tokens
        or (cache_read and read_rate is None)
        or (cache_write and write_rate is None)
    ):
        return None, None
    ordinary_input = usage.input_tokens - cache_read
    if not write_surcharge:
        ordinary_input -= cache_write
    cost = usage.output_tokens * profile.output_usd_per_million
    cost += cache_read * (read_rate or Decimal(0))
    cost += cache_write * (write_rate or Decimal(0))
    cost += ordinary_input * profile.input_usd_per_million
    return (cost / MILLION).quantize(COST_QUANTUM), profile.version
