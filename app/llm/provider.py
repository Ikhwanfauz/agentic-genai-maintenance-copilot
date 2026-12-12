import httpx
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_openai import ChatOpenAI
from pydantic import SecretStr

from app.core.config import Settings, get_settings
from app.llm.exceptions import LLMConfigurationError
from app.llm.groq_wire import GROQ_BASE_URL, GROQ_CHAT_URL, GROQ_MODEL, GROQ_REASONING
from app.schemas.inference_budget import GuardedInferenceProfile
from app.schemas.model_usage import PriceProfile


def _require_secret(secret: SecretStr | None, environment_variable: str) -> str:
    if secret is None or not secret.get_secret_value().strip():
        raise LLMConfigurationError(
            f"{environment_variable} is required for the selected LLM provider."
        )

    return secret.get_secret_value()


def _require_text(value: str | None, environment_variable: str) -> str:
    if value is None or not value.strip():
        raise LLMConfigurationError(
            f"{environment_variable} is required for the selected LLM provider."
        )

    return value.strip()


def _build_azure_v1_base_url(endpoint: str) -> str:
    normalized_endpoint = endpoint.rstrip("/")

    if normalized_endpoint.endswith("/openai/v1"):
        return f"{normalized_endpoint}/"

    return f"{normalized_endpoint}/openai/v1/"


def create_chat_model(
    settings: Settings | None = None,
    *,
    http_client: httpx.Client | None = None,
    guarded: tuple[GuardedInferenceProfile, PriceProfile] | None = None,
) -> BaseChatModel:
    resolved_settings = settings or get_settings()
    if resolved_settings.llm_provider == "groq":
        from app.services.guarded_inference import GuardedInference

        # Check the transport selected for the URL, including HTTPX mount overrides.
        transport = (
            http_client._transport_for_url(httpx.URL(GROQ_CHAT_URL))
            if type(http_client) is httpx.Client
            else None
        )
        if (
            resolved_settings.app_env != "test"
            or resolved_settings.llm_model != GROQ_MODEL
            or resolved_settings.llm_reasoning_effort not in GROQ_REASONING
            or guarded is None
            or type(transport) is not GuardedInference
            or transport.settings is not resolved_settings
            or http_client.follow_redirects
            or http_client.trust_env
        ):
            raise LLMConfigurationError("Groq requires the approved mock-only guarded client.")
        if transport.approved() != guarded:
            raise LLMConfigurationError("Groq fixture authorization does not match the client.")
    options = {"http_client": http_client} if http_client is not None else {}
    timeout = resolved_settings.llm_timeout_seconds
    if guarded is not None:
        if http_client is None:
            raise LLMConfigurationError("Guarded inference requires a guarded HTTP client.")
        profile, price = guarded
        timeout = min(timeout, profile.inference_deadline_seconds)

        def reject_async(_request: httpx.Request) -> httpx.Response:
            raise LLMConfigurationError("Asynchronous guarded inference is not enabled.")

        options.update(
            http_async_client=httpx.AsyncClient(
                transport=httpx.MockTransport(reject_async),
                follow_redirects=False,
                trust_env=False,
            ),
            max_tokens=profile.output_token_cap,
            service_tier=price.tier,
            use_responses_api=False,
            streaming=False,
        )
    max_retries = 0 if guarded is not None else resolved_settings.llm_max_retries

    if resolved_settings.llm_provider == "groq":
        return ChatOpenAI(
            model=GROQ_MODEL,
            base_url=GROQ_BASE_URL,
            api_key=_require_secret(resolved_settings.groq_api_key, "GROQ_API_KEY"),
            reasoning_effort=resolved_settings.llm_reasoning_effort,
            timeout=timeout,
            max_retries=0,
            extra_body={"include_reasoning": False},
            **options,
        )

    if resolved_settings.llm_provider == "openai":
        api_key = _require_secret(
            resolved_settings.openai_api_key,
            "OPENAI_API_KEY",
        )

        return ChatOpenAI(
            model=resolved_settings.llm_model,
            api_key=api_key,
            reasoning_effort=resolved_settings.llm_reasoning_effort,
            timeout=timeout,
            max_retries=max_retries,
            **({"base_url": "https://api.openai.com/v1/"} if guarded is not None else {}),
            **options,
        )

    api_key = _require_secret(
        resolved_settings.azure_openai_api_key,
        "AZURE_OPENAI_API_KEY",
    )
    endpoint = _require_text(
        resolved_settings.azure_openai_endpoint,
        "AZURE_OPENAI_ENDPOINT",
    )
    deployment = _require_text(
        resolved_settings.azure_openai_deployment,
        "AZURE_OPENAI_DEPLOYMENT",
    )

    return ChatOpenAI(
        model=deployment,
        base_url=_build_azure_v1_base_url(endpoint),
        api_key=api_key,
        reasoning_effort=resolved_settings.llm_reasoning_effort,
        timeout=timeout,
        max_retries=max_retries,
        **options,
    )
