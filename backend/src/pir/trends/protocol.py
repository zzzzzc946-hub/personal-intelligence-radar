from collections.abc import Callable
from datetime import UTC, datetime
from typing import Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field

from pir.core.contracts import ProviderResult


class SidecarHealth(BaseModel):
    model_config = ConfigDict(frozen=True)

    provider: str = Field(min_length=1, max_length=64)
    status: str = Field(pattern="^(healthy|degraded|unavailable)$")
    checked_at: datetime
    version: str | None = None
    error_code: str | None = None


class TrendFetchResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    source_key: str = Field(min_length=1, max_length=256)
    provider_result: ProviderResult


@runtime_checkable
class TrendAdapter(Protocol):
    def fetch_latest(self, source_key: str, limit: int = 50) -> ProviderResult: ...

    def health(self) -> SidecarHealth: ...


def select_trend_adapter(
    sidecar_health: SidecarHealth,
    sidecar_adapter: TrendAdapter,
    fallback_adapter: TrendAdapter,
) -> TrendAdapter:
    if sidecar_health.status == "unavailable":
        return fallback_adapter
    return sidecar_adapter


def utc_now() -> datetime:
    return datetime.now(UTC)


Clock = Callable[[], datetime]
