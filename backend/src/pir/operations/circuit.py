from collections.abc import Callable
from dataclasses import dataclass
from threading import Lock
from time import monotonic
from typing import Literal

from pir.operations.limits import ProviderCapabilityKey

CircuitState = Literal["closed", "open", "half_open"]


@dataclass(frozen=True)
class CircuitDecision:
    allowed: bool
    state: CircuitState
    reason: str | None = None


@dataclass
class _Circuit:
    state: CircuitState = "closed"
    failure_count: int = 0
    opened_at: float | None = None
    half_open_probe_in_flight: bool = False


class CircuitBreakerRegistry:
    def __init__(
        self,
        *,
        failure_threshold: int,
        open_duration_seconds: float,
        clock: Callable[[], float] = monotonic,
    ) -> None:
        if failure_threshold < 1:
            raise ValueError("failure_threshold must be at least 1")
        if open_duration_seconds <= 0:
            raise ValueError("open_duration_seconds must be positive")
        self._failure_threshold = failure_threshold
        self._open_duration_seconds = open_duration_seconds
        self._clock = clock
        self._circuits: dict[ProviderCapabilityKey, _Circuit] = {}
        self._lock = Lock()

    def admit(self, key: ProviderCapabilityKey) -> CircuitDecision:
        with self._lock:
            circuit = self._circuits.setdefault(key, _Circuit())
            if circuit.state == "closed":
                return CircuitDecision(allowed=True, state="closed")
            if circuit.state == "open":
                assert circuit.opened_at is not None
                if self._clock() - circuit.opened_at < self._open_duration_seconds:
                    return CircuitDecision(allowed=False, state="open", reason="circuit_open")
                circuit.state = "half_open"
                circuit.half_open_probe_in_flight = False
            if circuit.half_open_probe_in_flight:
                return CircuitDecision(
                    allowed=False,
                    state="half_open",
                    reason="half_open_probe_in_flight",
                )
            circuit.half_open_probe_in_flight = True
            return CircuitDecision(allowed=True, state="half_open", reason="half_open_probe")

    def record_success(self, key: ProviderCapabilityKey) -> None:
        with self._lock:
            circuit = self._circuits.setdefault(key, _Circuit())
            circuit.state = "closed"
            circuit.failure_count = 0
            circuit.opened_at = None
            circuit.half_open_probe_in_flight = False

    def record_failure(self, key: ProviderCapabilityKey, category: str) -> None:
        with self._lock:
            circuit = self._circuits.setdefault(key, _Circuit())
            if category in {"authentication", "permission"}:
                self._open(circuit)
                return
            if category != "retryable":
                return
            if circuit.state == "half_open":
                self._open(circuit)
                return
            circuit.failure_count += 1
            if circuit.failure_count >= self._failure_threshold:
                self._open(circuit)

    def _open(self, circuit: _Circuit) -> None:
        circuit.state = "open"
        circuit.opened_at = self._clock()
        circuit.half_open_probe_in_flight = False
