from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, model_validator

COUNTER_VERSION = 1
COST_QUANTUM = Decimal("0.000000000001")
Rate = Annotated[Decimal, Field(ge=0, max_digits=12, decimal_places=6)]
Provider = Literal["openai", "azure_openai", "groq"]
Purpose = Literal["investigation", "synthesis"]


class PriceProfile(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)

    version: str = Field(min_length=1, max_length=100)
    effective_on: date
    source: HttpUrl
    provider: Provider
    model: str = Field(min_length=1, max_length=200)
    tier: str = Field(min_length=1, max_length=100)
    deployment: str | None = Field(default=None, min_length=1, max_length=200)
    region: str | None = Field(default=None, min_length=1, max_length=100)
    sku: str | None = Field(default=None, min_length=1, max_length=100)
    input_usd_per_million: Rate
    output_usd_per_million: Rate
    cache_read_usd_per_million: Rate | None = None
    cache_write_usd_per_million: Rate | None = None
    cache_write_mode: Literal["replacement", "surcharge"] | None = None

    @model_validator(mode="after")
    def validate_billing_scope(self) -> "PriceProfile":
        expected_host = {
            "openai": "openai.com",
            "azure_openai": "microsoft.com",
            "groq": "groq.com",
        }[self.provider]
        host = self.source.host or ""
        if (
            self.source.scheme != "https"
            or (host != expected_host and not host.endswith(f".{expected_host}"))
            or self.source.username is not None
            or self.source.password is not None
        ):
            raise ValueError("Use an official HTTPS source for this provider's rates.")
        scope = (self.deployment, self.region, self.sku)
        if self.provider == "azure_openai" and not all(scope):
            raise ValueError("Azure pricing requires deployment, region and billing SKU.")
        if self.provider == "openai" and any(scope):
            raise ValueError("OpenAI direct pricing cannot include Azure billing scope.")
        if self.provider == "groq" and (any(scope) or not self.version.startswith("synthetic-")):
            raise ValueError("Groq accepts only unscoped synthetic fixture pricing.")
        if (self.cache_write_mode is None) != (self.cache_write_usd_per_million is None):
            raise ValueError("Cache-write pricing requires an explicit billing mode and rate.")
        return self
