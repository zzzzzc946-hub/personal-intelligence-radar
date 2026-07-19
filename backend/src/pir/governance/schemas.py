from decimal import Decimal
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

ProviderHealthStatus = Literal["healthy", "degraded", "unavailable"]


class CapabilityDescriptor(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    provider: str = Field(min_length=1, max_length=64)
    tool_id: str | None = Field(default=None, min_length=1, max_length=256)
    platform: str = Field(min_length=1, max_length=64)
    capability: str = Field(min_length=1, max_length=128)
    health_status: ProviderHealthStatus
    estimated_cost_amount: Decimal | None = Field(
        default=None,
        ge=Decimal("0"),
        max_digits=20,
        decimal_places=8,
    )
    estimated_cost_unit: str | None = Field(default=None, min_length=1, max_length=32)
    requires_credentials: bool = False
    credentials_available: bool = False
    enabled: bool = True
    disabled_reason: str | None = Field(default=None, max_length=512)

    @field_validator("estimated_cost_amount", mode="before")
    @classmethod
    def reject_float_cost(cls, value: object) -> object:
        if isinstance(value, float):
            raise ValueError("float cost amounts are not allowed")
        return value

    @field_validator("estimated_cost_amount")
    @classmethod
    def validate_cost_scale(cls, value: Decimal | None) -> Decimal | None:
        if value is None:
            return value
        if not value.is_finite():
            raise ValueError("cost amounts must be finite")
        exponent = value.as_tuple().exponent
        if not isinstance(exponent, int):
            raise ValueError("cost amounts must have a finite decimal exponent")
        if exponent < -8:
            raise ValueError("cost amounts cannot exceed eight decimal places")
        return value

    @model_validator(mode="after")
    def validate_cost_pair(self) -> Self:
        if (self.estimated_cost_amount is None) != (self.estimated_cost_unit is None):
            raise ValueError("estimated cost amount and unit must be provided together")
        return self


class ProviderSelection(CapabilityDescriptor):
    estimated_cost_amount: Decimal = Field(
        ge=Decimal("0"),
        max_digits=20,
        decimal_places=8,
    )
    estimated_cost_unit: str = Field(min_length=1, max_length=32)
