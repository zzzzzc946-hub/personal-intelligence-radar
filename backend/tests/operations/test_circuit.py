from threading import Lock

from pir.operations.circuit import CircuitBreakerRegistry
from pir.operations.limits import ProviderCapabilityKey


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


def test_circuit_transitions_closed_open_half_open_closed() -> None:
    clock = FakeClock()
    key = ProviderCapabilityKey("tikhub", "douyin", "search", None)
    circuits = CircuitBreakerRegistry(
        failure_threshold=2,
        open_duration_seconds=30,
        clock=clock,
    )

    assert circuits.admit(key).state == "closed"
    circuits.record_failure(key, "retryable")
    assert circuits.admit(key).allowed is True
    circuits.record_failure(key, "retryable")
    assert circuits.admit(key).state == "open"

    clock.advance(30)
    probe = circuits.admit(key)
    assert probe.allowed is True
    assert probe.state == "half_open"
    second_probe = circuits.admit(key)
    assert second_probe.allowed is False
    assert second_probe.reason == "half_open_probe_in_flight"

    circuits.record_success(key)
    closed = circuits.admit(key)
    assert closed.allowed is True
    assert closed.state == "closed"


def test_authentication_and_permission_failures_open_immediately() -> None:
    clock = FakeClock()
    circuits = CircuitBreakerRegistry(
        failure_threshold=5,
        open_duration_seconds=30,
        clock=clock,
    )
    auth_key = ProviderCapabilityKey("qveris", "tools", "discover", "tool-a")
    permission_key = ProviderCapabilityKey("qveris", "tools", "discover", "tool-b")

    circuits.record_failure(auth_key, "authentication")
    circuits.record_failure(permission_key, "permission")

    assert circuits.admit(auth_key).state == "open"
    assert circuits.admit(permission_key).state == "open"


def test_tool_id_is_part_of_circuit_identity_and_failed_probe_reopens() -> None:
    clock = FakeClock()
    circuits = CircuitBreakerRegistry(
        failure_threshold=1,
        open_duration_seconds=10,
        clock=clock,
    )
    tool_a = ProviderCapabilityKey("qveris", "tools", "discover", "tool-a")
    tool_b = ProviderCapabilityKey("qveris", "tools", "discover", "tool-b")

    circuits.record_failure(tool_a, "retryable")
    assert circuits.admit(tool_a).state == "open"
    assert circuits.admit(tool_b).state == "closed"

    clock.advance(10)
    assert circuits.admit(tool_a).state == "half_open"
    circuits.record_failure(tool_a, "retryable")
    assert circuits.admit(tool_a).state == "open"
