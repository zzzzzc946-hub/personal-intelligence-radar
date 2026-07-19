from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from pir.core.contracts import UtcDatetime
from pir.governance.schemas import ProviderHealthStatus


class ProviderHealthSnapshot(BaseModel):
    model_config = ConfigDict(frozen=True)

    provider: str = Field(min_length=1, max_length=64)
    status: ProviderHealthStatus
    checked_at: UtcDatetime
    error_code: str | None = Field(default=None, max_length=128)
    message: str | None = Field(default=None, max_length=512)


def health_snapshot(
    *,
    provider: str,
    status: ProviderHealthStatus,
    checked_at: datetime,
    error_code: str | None = None,
    message: str | None = None,
) -> ProviderHealthSnapshot:
    return ProviderHealthSnapshot(
        provider=provider,
        status=status,
        checked_at=checked_at,
        error_code=error_code,
        message=message,
    )
