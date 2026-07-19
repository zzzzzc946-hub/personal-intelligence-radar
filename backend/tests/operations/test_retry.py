from datetime import UTC, datetime, timedelta

import pytest

from pir.operations.retry import classify_failure, next_retry


@pytest.mark.parametrize(
    ("error_code", "status_code", "expected"),
    [
        ("timeout", None, "retryable"),
        ("network_error", None, "retryable"),
        (None, 429, "retryable"),
        (None, 500, "retryable"),
        (None, 502, "retryable"),
        (None, 503, "retryable"),
        (None, 504, "retryable"),
        (None, 501, "permanent"),
        (None, 400, "permanent"),
        (None, 404, "permanent"),
        (None, 401, "authentication"),
        (None, 403, "permission"),
        ("invalid_parameters", None, "permanent"),
        ("invalid_parameters", 503, "permanent"),
    ],
)
def test_classify_failure_uses_explicit_retry_matrix(
    error_code: str | None,
    status_code: int | None,
    expected: str,
) -> None:
    assert classify_failure(error_code, status_code) == expected


def test_retry_after_wins_over_exponential_delay() -> None:
    now = datetime(2026, 7, 20, 10, 0, tzinfo=UTC)

    decision = next_retry(
        now,
        attempt=2,
        retry_after_seconds=17.5,
        jitter=lambda _: 999.0,
    )

    assert decision.action == "retry"
    assert decision.reason == "retry_after"
    assert decision.delay_seconds == 17.5
    assert decision.next_attempt_at == now + timedelta(seconds=17.5)


def test_retry_uses_bounded_exponential_delay_and_stops_at_max_attempts() -> None:
    now = datetime(2026, 7, 20, 10, 0, tzinfo=UTC)

    retry = next_retry(
        now,
        attempt=3,
        retry_after_seconds=None,
        jitter=lambda delay: delay + 0.25,
        base_delay_seconds=2.0,
        max_delay_seconds=5.0,
        max_attempts=4,
    )
    stopped = next_retry(
        now,
        attempt=4,
        retry_after_seconds=None,
        jitter=lambda delay: delay,
        max_attempts=4,
    )

    assert retry.action == "retry"
    assert retry.delay_seconds == 5.0
    assert retry.next_attempt_at == now + timedelta(seconds=5)
    assert stopped.action == "stop"
    assert stopped.next_attempt_at is None
