from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any

from pydantic import AfterValidator, BaseModel, ConfigDict, Field


def require_aware_datetime(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("datetime must be timezone-aware")
    return value


AwareDatetime = Annotated[datetime, AfterValidator(require_aware_datetime)]


class CostAmount(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True)

    amount: Decimal = Field(ge=Decimal("0"))
    unit: str = Field(min_length=1, max_length=32)


class ProviderEnvelope(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    provider: str = Field(min_length=1, max_length=64)
    platform: str = Field(min_length=1, max_length=64)
    capability: str = Field(min_length=1, max_length=128)
    schema_version: str = Field(min_length=1, max_length=128)
    request_id: str | None = Field(default=None, max_length=256)
    collected_at: AwareDatetime
    parameters_summary: dict[str, Any] = Field(default_factory=dict)
    raw_payload_reference: str = Field(min_length=1, max_length=1024)
    estimated_cost: CostAmount | None = None
    actual_cost: CostAmount | None = None
