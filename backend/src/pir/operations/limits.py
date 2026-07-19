from collections.abc import Callable
from dataclasses import dataclass
from threading import Lock
from time import monotonic


@dataclass(frozen=True)
class ProviderCapabilityKey:
    provider: str
    platform: str
    capability: str
    tool_id: str | None


@dataclass(frozen=True)
class RateLimitDecision:
    allowed: bool
    retry_after_seconds: float | None
    remaining: float


@dataclass
class _Bucket:
    tokens: float
    updated_at: float


class TokenBucketRateLimiter:
    def __init__(
        self,
        *,
        capacity: int,
        refill_rate: float,
        clock: Callable[[], float] = monotonic,
    ) -> None:
        if capacity < 1:
            raise ValueError("capacity must be at least 1")
        if refill_rate <= 0:
            raise ValueError("refill_rate must be positive")
        self._capacity = float(capacity)
        self._refill_rate = refill_rate
        self._clock = clock
        self._buckets: dict[ProviderCapabilityKey, _Bucket] = {}
        self._lock = Lock()

    def admit(self, key: ProviderCapabilityKey, cost: float = 1.0) -> RateLimitDecision:
        if cost <= 0 or cost > self._capacity:
            raise ValueError("cost must be positive and no greater than capacity")
        with self._lock:
            now = self._clock()
            bucket = self._buckets.setdefault(key, _Bucket(self._capacity, now))
            elapsed = max(0.0, now - bucket.updated_at)
            bucket.tokens = min(
                self._capacity,
                bucket.tokens + elapsed * self._refill_rate,
            )
            bucket.updated_at = now
            if bucket.tokens >= cost:
                bucket.tokens -= cost
                return RateLimitDecision(
                    allowed=True,
                    retry_after_seconds=None,
                    remaining=bucket.tokens,
                )
            retry_after = (cost - bucket.tokens) / self._refill_rate
            return RateLimitDecision(
                allowed=False,
                retry_after_seconds=retry_after,
                remaining=bucket.tokens,
            )
