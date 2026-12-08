from functools import lru_cache
from typing import Annotated, Literal

from pydantic import Field, SecretStr, TypeAdapter, ValidationError, ValidationInfo, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

from app.schemas.inference_budget import BudgetPolicy, GuardedInferenceProfile
from app.schemas.model_usage import PriceProfile

_INFERENCE_CONFIG = {
    "llm_price_profiles": TypeAdapter(list[PriceProfile]),
    "llm_budget_policy": TypeAdapter(BudgetPolicy | None),
    "llm_guarded_profile": TypeAdapter(GuardedInferenceProfile | None),
}


class Settings(BaseSettings):
    app_name: str = "Agentic GenAI Maintenance Copilot"
    app_env: Literal["development", "test", "production"] = "development"
    app_version: str = "0.1.0"
    log_level: str = "INFO"
    api_host: str = "127.0.0.1"
    api_port: int = 8000
    maintenance_api_base_url: str = "http://127.0.0.1:8000"
    maintenance_api_timeout_seconds: float = Field(default=120.0, gt=0)
    database_url: str = "sqlite:///./data/maintenance_copilot.db"
    langgraph_checkpoint_path: str = "./data/langgraph_checkpoints.sqlite"
    langgraph_checkpoint_backend: Literal["sqlite", "postgres"] = "sqlite"
    auth_issuer: str | None = None
    auth_audience: str = "maintenance-copilot-api"
    auth_jwks_url: str | None = None
    auth_token_max_seconds: int = Field(default=600, ge=60, le=600)
    investigation_retention_days: int = Field(default=30, ge=1)
    log_file: str | None = None

    engineering_docs_path: str = "./data/engineering_docs"

    embedding_model_name: str = "sentence-transformers/all-MiniLM-L6-v2"
    engineering_docs_collection: str = "engineering_docs"

    llm_provider: Literal["openai", "azure_openai"] = "openai"
    llm_model: str = "gpt-5.4-mini"
    llm_reasoning_effort: Literal["none", "low", "medium", "high"] = "low"
    llm_timeout_seconds: float = Field(default=30.0, gt=0)
    llm_max_retries: int = Field(default=2, ge=0, le=10)
    llm_price_profiles: Annotated[list[PriceProfile], NoDecode] = Field(default_factory=list)
    llm_budget_policy: Annotated[BudgetPolicy | None, NoDecode] = None
    llm_guarded_profile: Annotated[GuardedInferenceProfile | None, NoDecode] = None

    openai_api_key: SecretStr | None = None

    azure_openai_api_key: SecretStr | None = None
    azure_openai_endpoint: str | None = None
    azure_openai_deployment: str | None = None
    azure_openai_billing_region: str | None = Field(default=None, max_length=100)
    azure_openai_billing_sku: str | None = Field(default=None, max_length=100)

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    @field_validator(
        "llm_price_profiles", "llm_budget_policy", "llm_guarded_profile", mode="before"
    )
    @classmethod
    def _read_inference_config(cls, value: object, info: ValidationInfo) -> object:
        # Invalid inference configuration disables admission without blocking approval recovery.
        adapter = _INFERENCE_CONFIG[info.field_name]
        try:
            if isinstance(value, str):
                return adapter.validate_json(value)
            return adapter.validate_python(value)
        except ValidationError:
            return [] if info.field_name == "llm_price_profiles" else None


@lru_cache
def get_settings() -> Settings:
    return Settings()
