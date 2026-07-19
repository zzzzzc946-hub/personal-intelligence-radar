import random
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal

FailureCategory = Literal["retryable", "permanent", "authentication", "permission"]
RetryAction = Literal["retry", "stop"]

_RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}
_TIMEOUT_CODES = {"timeout", "timed_out", "read_timeout", "connect_timeout"}
_NETWORK_CODES = {
    "network",
    "network_error",
    "connection_error",
    "connection_reset",
    "dns_error",
}
_AUTHENTICATION_CODES = {"authentication", "authentication_error", "invalid_api_key"}
_PERMISSION_CODES = {"permission", "permission_error", "forbidden"}
_PERMANENT_CODES = {
    "invalid_parameters",
    "invalid_request",
    "not_found",
    "schema_mismatch",
}


@dataclass(frozen=True)
class RetryDecision:
    action: RetryAction
    reason: str
    next_attempt_at: datetime | None
    delay_seconds: float | None


def classify_failure(error_code: str | None, status_code: int | None) -> FailureCategory:
    normalized = error_code.strip().lower() if error_code else None
    if normalized in _AUTHENTICATION_CODES or status_code == 401:
        return "authentication"
    if normalized in _PERMISSION_CODES or status_code == 403:
        return "permission"
    if normalized in _PERMANENT_CODES:
        return "permanent"
    if normalized in _TIMEOUT_CODES or normalized in _NETWORK_CODES:
        return "retryable"
    if status_code in _RETRYABLE_STATUS_CODES:
        return "retryable"
    return "permanent"


def _default_jitter(delay: float) -> float:
    return random.uniform(delay * 0.9, delay * 1.1)


def next_retry(
    now: datetime,
    attempt: int,
    retry_after_seconds: float | None,
    *,
    jitter: Callable[[float], float] = _default_jitter,
    base_delay_seconds: float = 1.0,
    max_delay_seconds: float = 60.0,
    max_attempts: int = 5,
) -> RetryDecision:
    if attempt < 1:
        raise ValueError("attempt must be at least 1")
    if max_attempts < 1:
        raise ValueError("max_attempts must be at least 1")
    if base_delay_seconds <= 0 or max_delay_seconds <= 0:
        raise ValueError("retry delays must be positive")
    if attempt >= max_attempts:
        return RetryDecision(
            action="stop",
            reason="max_attempts",
            next_attempt_at=None,
            delay_seconds=None,
        )

    if retry_after_seconds is not None:
        delay = max(0.0, retry_after_seconds)
        reason = "retry_after"
    else:
        exponential = base_delay_seconds * (2 ** (attempt - 1))
        delay = min(max_delay_seconds, max(0.0, jitter(exponential)))
        reason = "exponential_backoff"
    return RetryDecision(
        action="retry",
        reason=reason,
        next_attempt_at=now + timedelta(seconds=delay),
        delay_seconds=delay,
    )
