import uuid
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal

from sqlalchemy.orm import Session

from pir.core.contracts import ProviderResult
from pir.governance.schemas import ProviderSelection
from pir.governance.service import (
    AdmittedToolCall,
    admit_tool_call,
    finalize_failure,
    finalize_success,
)
from pir.operations.circuit import CircuitBreakerRegistry
from pir.operations.limits import ProviderCapabilityKey, TokenBucketRateLimiter
from pir.operations.retry import classify_failure

SessionFactory = Callable[[], Session]


@dataclass(frozen=True)
class JobExecutionResult:
    summary: dict[str, Any]
    terminal_status: Literal["succeeded", "partially_succeeded"] = "succeeded"

    def __post_init__(self) -> None:
        if self.terminal_status not in {"succeeded", "partially_succeeded"}:
            raise ValueError("terminal_status must be succeeded or partially_succeeded")


class JobExecutionError(RuntimeError):
    def __init__(
        self,
        error_code: str,
        message: str,
        *,
        status_code: int | None = None,
        retry_after_seconds: float | None = None,
        summary: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.error_code = error_code
        self.message = message
        self.status_code = status_code
        self.retry_after_seconds = retry_after_seconds
        self.summary = summary


@dataclass(frozen=True)
class GovernedProviderCall:
    workspace_id: uuid.UUID
    selection: ProviderSelection
    parameters_summary: dict[str, Any]
    budget_idempotency_key: str
    invoke: Callable[[], ProviderResult]


class GovernedJobRunner:
    def __init__(
        self,
        session_factory: SessionFactory,
        *,
        admit: Callable[..., AdmittedToolCall] = admit_tool_call,
        finalize_success: Callable[[SessionFactory, uuid.UUID, ProviderResult], None] = (
            finalize_success
        ),
        finalize_failure: Callable[[SessionFactory, uuid.UUID, str, str], None] = (
            finalize_failure
        ),
        rate_limiter: TokenBucketRateLimiter | None = None,
        circuits: CircuitBreakerRegistry | None = None,
    ) -> None:
        self._session_factory = session_factory
        self._admit = admit
        self._finalize_success = finalize_success
        self._finalize_failure = finalize_failure
        self._rate_limiter = rate_limiter
        self._circuits = circuits

    def run(self, call: GovernedProviderCall) -> ProviderResult:
        identity = ProviderCapabilityKey(
            provider=call.selection.provider,
            platform=call.selection.platform,
            capability=call.selection.capability,
            tool_id=call.selection.tool_id,
        )
        admission = self._admit(
            self._session_factory,
            workspace_id=call.workspace_id,
            selection=call.selection,
            summary=call.parameters_summary,
            idempotency_key=call.budget_idempotency_key,
        )
        if self._rate_limiter is not None:
            rate_limit = self._rate_limiter.admit(identity)
            if not rate_limit.allowed:
                error = JobExecutionError(
                    "rate_limited",
                    "provider capability rate limit exceeded",
                    status_code=429,
                    retry_after_seconds=rate_limit.retry_after_seconds,
                )
                self._finalize_failure(
                    self._session_factory,
                    admission.audit.tool_call_id,
                    error.error_code,
                    error.message,
                )
                raise error
        if self._circuits is not None:
            circuit = self._circuits.admit(identity)
            if not circuit.allowed:
                error = JobExecutionError(
                    "circuit_open",
                    "provider capability circuit is open",
                    status_code=503,
                )
                self._finalize_failure(
                    self._session_factory,
                    admission.audit.tool_call_id,
                    error.error_code,
                    error.message,
                )
                raise error
        try:
            result = call.invoke()
        except Exception as exc:
            error_code = getattr(exc, "error_code", "provider_exception")
            status_code = getattr(exc, "status_code", None)
            if self._circuits is not None:
                self._circuits.record_failure(
                    identity,
                    classify_failure(error_code, status_code),
                )
            self._finalize_failure(
                self._session_factory,
                admission.audit.tool_call_id,
                str(error_code),
                str(exc),
            )
            raise
        if self._circuits is not None:
            self._circuits.record_success(identity)
        self._finalize_success(
            self._session_factory,
            admission.audit.tool_call_id,
            result,
        )
        return result
