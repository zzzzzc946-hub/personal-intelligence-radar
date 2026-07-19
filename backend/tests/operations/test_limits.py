from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Lock

import pytest

from pir.operations.limits import ProviderCapabilityKey, TokenBucketRateLimiter


class FakeClock:
    def __init__(self) -> None:
        self.value = 100.0
        self._lock = Lock()

    def __call__(self) -> float:
        with self._lock:
            return self.value

    def advance(self, seconds: float) -> None:
        with self._lock:
            self.value += seconds


def test_concurrent_admissions_never_exceed_capacity() -> None:
    clock = FakeClock()
    limiter = TokenBucketRateLimiter(capacity=3, refill_rate=1.0, clock=clock)
    key = ProviderCapabilityKey("qveris", "tools", "discover", "web-search")
    barrier = Barrier(10)

    def admit() -> bool:
        barrier.wait()
        return limiter.admit(key).allowed

    with ThreadPoolExecutor(max_workers=10) as executor:
        decisions = list(executor.map(lambda _: admit(), range(10)))

    assert sum(decisions) == 3


def test_rate_limit_refills_and_returns_retry_after() -> None:
    clock = FakeClock()
    limiter = TokenBucketRateLimiter(capacity=1, refill_rate=0.5, clock=clock)
    key = ProviderCapabilityKey("rss", "rss", "poll", None)

    assert limiter.admit(key).allowed is True
    denied = limiter.admit(key)
    assert denied.allowed is False
    assert denied.retry_after_seconds == pytest.approx(2.0)

    clock.advance(2.0)
    assert limiter.admit(key).allowed is True


def test_tool_id_is_part_of_rate_limit_identity() -> None:
    clock = FakeClock()
    limiter = TokenBucketRateLimiter(capacity=1, refill_rate=1.0, clock=clock)
    tool_a = ProviderCapabilityKey("qveris", "tools", "discover", "tool-a")
    tool_b = ProviderCapabilityKey("qveris", "tools", "discover", "tool-b")

    assert limiter.admit(tool_a).allowed is True
    assert limiter.admit(tool_a).allowed is False
    assert limiter.admit(tool_b).allowed is True
