from typing import Any, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, field_validator

from pir.core.contracts import CostAmount, ProviderResult, UtcDatetime
from pir.platforms.endpoints import TikHubEndpoint


class LiveCallPermit(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    endpoint_key: str = Field(min_length=1, max_length=256)
    api_key_present: Literal[True]
    quoted_cost: CostAmount
    spend_cap: CostAmount
    pricing_checked_at: UtcDatetime
    confirmation_id: str = Field(min_length=1, max_length=256)

    @field_validator("quoted_cost", "spend_cap")
    @classmethod
    def validate_cost_precision(cls, value: CostAmount) -> CostAmount:
        amount = value.amount
        exponent = amount.as_tuple().exponent
        if not isinstance(exponent, int) or exponent < -8:
            raise ValueError("cost amounts cannot exceed eight decimal places")
        digits = amount.as_tuple().digits
        integer_digits = max(len(digits) + exponent, 0)
        if len(digits) > 20 or integer_digits > 12:
            raise ValueError("cost amounts cannot exceed twenty digits")
        return value


class TikHubPageResult(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    result: ProviderResult
    raw_payload: dict[str, Any] = Field(exclude=True)
    next_cursor: str | None = Field(default=None, exclude=True)
    has_more: bool = False


class TikHubTransport(Protocol):
    @property
    def api_key_present(self) -> bool: ...

    def request(
        self,
        endpoint: TikHubEndpoint,
        parameters: dict[str, Any],
    ) -> dict[str, Any]: ...
