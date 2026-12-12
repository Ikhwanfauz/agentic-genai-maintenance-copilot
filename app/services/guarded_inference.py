import json
from collections.abc import Callable
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import ROUND_CEILING
from hashlib import sha256

import httpx
from langchain_core.messages import BaseMessage
from langchain_core.runnables import Runnable
from langgraph.runtime import get_runtime
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.llm.groq_wire import (
    GROQ_CHAT_URL,
    GROQ_MODEL,
    GROQ_REASONING,
    GROQ_TIER,
    diagnosis_response_format,
)
from app.llm.provider import _build_azure_v1_base_url
from app.llm.usage import MILLION, ProviderUsage, capture_request, captured_usage
from app.schemas.inference_budget import (
    CANARY_SCOPE_PREFIX,
    GuardedInferenceProfile,
    ReservationRequest,
    SyntheticCanaryPermit,
)
from app.schemas.model_usage import COST_QUANTUM, PriceProfile, Purpose
from app.services.inference_budget import BudgetDenied, BudgetReservations, BudgetUnavailable

CHAT_FIELDS = frozenset(
    {
        "model",
        "messages",
        "max_completion_tokens",
        "service_tier",
        "stream",
        "reasoning_effort",
        "tools",
        "parallel_tool_calls",
        "response_format",
        "n",
    }
)
OPENAI_CHAT = httpx.URL("https://api.openai.com/v1/chat/completions")


def synthetic_configuration_digest(
    settings: Settings, price: PriceProfile, tools: tuple[dict, ...]
) -> str:
    scope = settings.llm_budget_policy
    profile = settings.llm_guarded_profile
    payload = {
        "provider": settings.llm_provider,
        "model": settings.llm_model,
        "reasoning": settings.llm_reasoning_effort,
        "timeout_seconds": settings.llm_timeout_seconds,
        "policy": scope.model_dump(mode="json") if scope else None,
        "profile": profile.model_dump(mode="json") if profile else None,
        "price": price.model_dump(mode="json"),
        "tools": tools,
        "diagnosis": diagnosis_response_format(),
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return sha256(canonical.encode()).hexdigest()


@dataclass
class _Task:
    run_id: str
    task_id: str
    purpose: Purpose
    profile: GuardedInferenceProfile
    price: PriceProfile
    dispatched: bool = False
    rate_limited: bool = False
    retry_after: int | None = None


class GuardedInference(httpx.BaseTransport):
    """One-use guard on the final synchronous HTTP request, enabled only with a test transport."""

    def __init__(
        self,
        settings: Settings,
        sessions: Callable[[], Session],
        fixture_transport: httpx.MockTransport | None = None,
        *,
        groq_tools: tuple[dict, ...] = (),
        canary_permit: SyntheticCanaryPermit | None = None,
    ) -> None:
        self.settings = settings
        self.budget = BudgetReservations(
            sessions, settings.llm_budget_policy, settings, canary_permit=canary_permit
        )
        self.fixture_transport = fixture_transport
        self.groq_tools = groq_tools
        self.canary_permit = canary_permit
        self._task: ContextVar[_Task | None] = ContextVar("guarded_inference_task", default=None)

    def approved(self) -> tuple[GuardedInferenceProfile, PriceProfile]:
        profile = self.settings.llm_guarded_profile
        if (
            self.settings.app_env != "test"
            or not isinstance(self.fixture_transport, httpx.MockTransport)
            or self.settings.llm_budget_policy is None
            or profile is None
        ):
            raise BudgetUnavailable(
                "Explicit guarded inference approval is required for this runtime."
            )
        is_canary_scope = self.settings.llm_budget_policy.scope.startswith(CANARY_SCOPE_PREFIX)
        if is_canary_scope and (
            self.canary_permit is None or type(self.fixture_transport) is not httpx.MockTransport
        ):
            raise BudgetUnavailable(
                "A synthetic canary permit and exact mock transport are required."
            )
        if self.canary_permit is not None and not is_canary_scope:
            raise BudgetUnavailable("Canary permit requires its isolated synthetic budget scope.")
        matches = [
            price
            for price in self.settings.llm_price_profiles
            if price.version == profile.price_version
        ]
        if len(matches) != 1:
            raise BudgetUnavailable("The approved price version is missing or ambiguous.")
        price = matches[0]
        today = datetime.now(UTC).date()
        settings = self.settings
        expected = self._request_identity()
        if (
            price.provider != settings.llm_provider
            or not price.effective_on <= today <= profile.approval_through
            or price.model != settings.llm_model
            or (
                settings.llm_provider == "groq"
                and (
                    price.tier != GROQ_TIER
                    or not price.version.startswith("synthetic-")
                    or settings.llm_reasoning_effort not in GROQ_REASONING
                )
            )
            or (
                settings.llm_provider == "azure_openai"
                and (
                    price.deployment,
                    price.region,
                    price.sku,
                )
                != (
                    expected[1],
                    settings.azure_openai_billing_region,
                    settings.azure_openai_billing_sku,
                )
            )
            or price.cache_read_usd_per_million is None
            or price.cache_write_usd_per_million is None
            or price.cache_write_mode is None
        ):
            raise BudgetUnavailable(
                "The approved tariff does not cover the configured inference profile."
            )
        return profile, price

    def _request_identity(self) -> tuple[httpx.URL, str]:
        if self.settings.llm_provider == "openai":
            return OPENAI_CHAT, self.settings.llm_model
        if self.settings.llm_provider == "groq":
            if self.settings.llm_model != GROQ_MODEL:
                raise BudgetUnavailable("The Groq model is outside the fixture allowlist.")
            return httpx.URL(GROQ_CHAT_URL), GROQ_MODEL
        deployment = self.settings.azure_openai_deployment
        try:
            endpoint = httpx.URL(self.settings.azure_openai_endpoint or "")
        except httpx.InvalidURL as error:
            raise BudgetUnavailable("The configured Azure endpoint is invalid.") from error
        if (
            not deployment
            or endpoint.scheme != "https"
            or not endpoint.host.endswith(".openai.azure.com")
            or endpoint.port not in (None, 443)
            or endpoint.userinfo
            or endpoint.query
            or endpoint.fragment
            or endpoint.path.rstrip("/") not in ("", "/openai/v1")
        ):
            raise BudgetUnavailable(
                "The Azure deployment endpoint is not an approved Chat Completions target."
            )
        return httpx.URL(_build_azure_v1_base_url(str(endpoint)) + "chat/completions"), deployment

    def invoke(
        self, run_id: str, purpose: Purpose, model: Runnable, messages: list[BaseMessage]
    ) -> object:
        profile, price = self.approved()
        execution = get_runtime().execution_info
        if execution is None or not execution.task_id:
            raise BudgetUnavailable("Guarded inference requires a durable task identity.")
        task = _Task(run_id, execution.task_id, purpose, profile, price)
        observations: list[ProviderUsage] = []
        task_token = self._task.set(task)
        usage_token = captured_usage.set(observations)
        try:
            result = model.invoke(messages)
        except Exception as error:
            if task.dispatched:
                try:
                    self._complete(task, observations, returned=False)
                except Exception:
                    error.add_note(
                        "Budget settlement could not be confirmed; its hold remains recorded."
                    )
                if self.settings.llm_provider == "groq":
                    if task.rate_limited:
                        advice = (
                            f" Retry after {task.retry_after} seconds."
                            if task.retry_after is not None
                            else ""
                        )
                        raise BudgetDenied("Groq fixture rate limit reached." + advice) from None
                    raise BudgetDenied("Groq fixture inference failed safely.") from None
            raise
        else:
            if not task.dispatched or self._complete(task, observations, returned=True):
                raise BudgetDenied("The model result could not be safely accounted for.")
            return result
        finally:
            captured_usage.reset(usage_token)
            self._task.reset(task_token)

    def _complete(self, task: _Task, observations: list[ProviderUsage], *, returned: bool) -> bool:
        return self.budget.complete_dispatch(
            task.run_id,
            task.task_id,
            observations,
            returned=returned,
            price=task.price,
        )

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        task = self._task.get()
        if (
            task is None
            or task.dispatched
            or not isinstance(self.fixture_transport, httpx.MockTransport)
            or self.settings.app_env != "test"
        ):
            raise BudgetDenied(
                "There is no unused guarded dispatch authorization for this request."
            )
        target, model = self._request_identity()
        if (
            request.method != "POST"
            or request.url != target
            or len(request.content) > task.profile.max_request_bytes
        ):
            raise BudgetDenied(
                "The final model request exceeds its approved target or size bounds."
            )
        try:
            payload = json.loads(request.content)
        except (ValueError, UnicodeError) as error:
            raise BudgetDenied("The final model request is not valid JSON.") from error
        groq = self.settings.llm_provider == "groq"
        if not _allowed_chat(payload, model, task, groq=groq) or (
            groq and not self._allowed_groq_stage(payload, task)
        ):
            raise BudgetDenied(
                "The final model request does not match its approved model or token limits."
            )
        if self.canary_permit is not None:
            self._verify_canary_wire(request, task)
        price = task.price
        input_rate = max(price.input_usd_per_million, price.cache_read_usd_per_million)
        if price.cache_write_mode == "surcharge":
            input_rate += price.cache_write_usd_per_million
        else:
            input_rate = max(input_rate, price.cache_write_usd_per_million)
        ceiling = (
            (
                input_rate * task.profile.input_token_ceiling
                + price.output_usd_per_million * task.profile.output_token_cap
            )
            / MILLION
        ).quantize(COST_QUANTUM, rounding=ROUND_CEILING)
        if ceiling <= 0:
            raise BudgetUnavailable(
                "The approved tariff does not establish a positive exposure bound."
            )
        reservation = ReservationRequest(
            run_id=task.run_id,
            task_id=task.task_id,
            profile_version=price.version,
            amount_usd=ceiling,
            input_token_bound=task.profile.input_token_ceiling,
            output_token_cap=task.profile.output_token_cap,
        )
        self.budget.reserve(reservation, task.purpose)
        self.budget.authorize_dispatch(
            task.run_id,
            task.task_id,
            request=reservation,
            pricing_window=(price.effective_on, task.profile.approval_through),
            run_deadline_seconds=task.profile.inference_deadline_seconds,
        )
        if self.canary_permit is not None:
            self._verify_canary_wire(request, task)
        task.dispatched = True
        capture_request(request)
        if groq:
            request.extensions["model_usage_provider"] = "groq"
        response = self.fixture_transport.handle_request(request)
        if groq:
            if response.status_code == 429:
                task.rate_limited = True
                value = response.headers.get("retry-after", "")
                if value.isascii() and value.isdecimal() and len(value) <= 5:
                    seconds = int(value)
                    task.retry_after = seconds if seconds <= 86_400 else None
            if response.status_code != 200 or not _valid_groq_reply(
                response, task.purpose, self.groq_tools
            ):
                response.close()
                raise BudgetDenied("The Groq fixture response could not be safely used.")
        return response

    def _verify_canary_wire(self, request: httpx.Request, task: _Task) -> None:
        permit = self.canary_permit
        if permit is None or task.purpose not in permit.stages:
            raise BudgetDenied("Missing synthetic canary stage approval.")
        digest = (
            permit.investigation_body_digest
            if task.purpose == "investigation"
            else permit.synthesis_body_digest
        )
        now = datetime.now(UTC)
        if (
            not permit.enabled
            or task.run_id != permit.run_id
            or now >= min(permit.expires_at, permit.quota_window_ends_at)
            or now.date() != task.profile.approval_through
            or str(request.url) != permit.endpoint
            or task.price.model != permit.model
            or task.price.tier != permit.tier
            or task.profile.input_token_ceiling != permit.input_token_bound
            or task.profile.output_token_cap != permit.output_token_cap
            or sha256(request.content).hexdigest() != digest
            or synthetic_configuration_digest(self.settings, task.price, self.groq_tools)
            != permit.configuration_digest
            or type(self.fixture_transport) is not httpx.MockTransport
        ):
            raise BudgetDenied("Final request does not match the synthetic canary permit.")

    def _allowed_groq_stage(self, payload: dict, task: _Task) -> bool:
        if (
            payload.get("include_reasoning") is not False
            or payload.get("reasoning_effort") != self.settings.llm_reasoning_effort
            or any("name" in message for message in payload["messages"])
        ):
            return False
        if task.purpose == "investigation":
            return (
                bool(self.groq_tools)
                and payload.get("tools") == list(self.groq_tools)
                and payload.get("parallel_tool_calls") is False
                and "response_format" not in payload
            )
        return (
            "tools" not in payload
            and "parallel_tool_calls" not in payload
            and payload.get("response_format") == diagnosis_response_format()
        )

    def close(self) -> None:
        if self.fixture_transport is not None:
            self.fixture_transport.close()


def _allowed_chat(payload: object, model: str, task: _Task, *, groq: bool = False) -> bool:
    fields = CHAT_FIELDS | {"include_reasoning"} if groq else CHAT_FIELDS
    if not isinstance(payload, dict) or payload.keys() - fields:
        return False
    cap = payload.get("max_completion_tokens")
    choices = payload.get("n", 1)
    if (
        payload.get("model") != model
        or payload.get("service_tier") != task.price.tier
        or type(cap) is not int
        or cap != task.profile.output_token_cap
        or type(choices) is not int
        or choices != 1
        or payload.get("stream", False) is not False
    ):
        return False
    tools = payload.get("tools", [])
    messages = payload.get("messages")
    response_format = payload.get("response_format")
    return (
        isinstance(tools, list)
        and all(isinstance(tool, dict) and tool.get("type") == "function" for tool in tools)
        and isinstance(messages, list)
        and bool(messages)
        and all(_text_message(message) for message in messages)
        and (
            response_format is None
            or isinstance(response_format, dict)
            and response_format.get("type") == "json_schema"
        )
    )


def _valid_groq_reply(response: httpx.Response, purpose: Purpose, tools: tuple[dict, ...]) -> bool:
    try:
        response.read()
        body = response.json()
        if body["model"] != GROQ_MODEL or body["object"] != "chat.completion":
            return False
        choices = body["choices"]
        if not isinstance(choices, list) or len(choices) != 1:
            return False
        choice = choices[0]
        message = choice["message"]
        calls = message.get("tool_calls")
        if message.get("role") != "assistant" or any(
            message.get(key)
            for key in (
                "refusal",
                "reasoning",
                "reasoning_content",
                "executed_tools",
                "function_call",
            )
        ):
            return False
        if choice["finish_reason"] == "stop":
            return calls in (None, []) and isinstance(message.get("content"), str)
        if (
            purpose != "investigation"
            or choice["finish_reason"] != "tool_calls"
            or not isinstance(calls, list)
            or len(calls) != 1
        ):
            return False
        call = calls[0]
        function = call["function"]
        return (
            call["type"] == "function"
            and isinstance(call["id"], str)
            and bool(call["id"])
            and function["name"] in {tool["function"]["name"] for tool in tools}
            and isinstance(json.loads(function["arguments"]), dict)
        )
    except (AttributeError, KeyError, TypeError, ValueError):
        return False


def _text_message(message: object) -> bool:
    if not isinstance(message, dict):
        return False
    role = message.get("role")
    content = message.get("content")
    common = {"role", "content", "name"}
    if role == "assistant":
        calls = message.get("tool_calls", [])
        return (
            message.keys() <= (common | {"tool_calls"})
            and isinstance(calls, list)
            and all(isinstance(call, dict) and call.get("type") == "function" for call in calls)
            and (isinstance(content, str) or content is None and bool(calls))
        )
    if role == "tool":
        return (
            message.keys() <= (common | {"tool_call_id"})
            and isinstance(content, str)
            and isinstance(message.get("tool_call_id"), str)
        )
    return (
        role in ("system", "developer", "user")
        and message.keys() <= common
        and isinstance(content, str)
    )
