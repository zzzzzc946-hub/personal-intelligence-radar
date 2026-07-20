import math
import uuid
from collections.abc import Callable, Mapping
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx2

from pir.core.contracts import ProviderEnvelope, ProviderResult
from pir.governance.health import ProviderHealthSnapshot, health_snapshot
from pir.governance.schemas import ProviderHealthStatus, ProviderSelection
from pir.operations.runner import GovernedJobRunner, GovernedProviderCall, JobExecutionError
from pir.platforms.endpoints import TikHubEndpoint, endpoint_by_key
from pir.platforms.protocol import LiveCallPermit, TikHubPageResult, TikHubTransport

Clock = Callable[[], datetime]
PageMapper = Callable[[TikHubEndpoint, dict[str, Any], datetime], TikHubPageResult]


def utc_now() -> datetime:
    return datetime.now(UTC)


class TikHubRequestError(JobExecutionError):
    pass


class TikHubHttpTransport:
    def __init__(
        self,
        client: httpx2.Client,
        *,
        api_key: str | None,
        base_url: str = "https://api.tikhub.io",
        timeout_seconds: float = 10.0,
        max_response_bytes: int = 5_000_000,
    ) -> None:
        if not math.isfinite(timeout_seconds) or not 0.1 <= timeout_seconds <= 30.0:
            raise ValueError("timeout_seconds must be finite and between 0.1 and 30")
        if not 1 <= max_response_bytes <= 10_000_000:
            raise ValueError("max_response_bytes must be between 1 and 10000000")
        self._client = client
        self._api_key = api_key.strip() if api_key and api_key.strip() else None
        self._base_url = base_url.rstrip("/")
        self._timeout = httpx2.Timeout(timeout_seconds)
        self._max_response_bytes = max_response_bytes

    @property
    def api_key_present(self) -> bool:
        return self._api_key is not None

    def request(
        self,
        endpoint: TikHubEndpoint,
        parameters: dict[str, Any],
    ) -> dict[str, Any]:
        if self._api_key is None:
            raise TikHubRequestError("missing_credentials", "TikHub credentials are unavailable")
        request_data: dict[str, Any]
        if endpoint.method == "GET":
            request_data = {"params": parameters}
        elif endpoint.method == "POST":
            request_data = {"json": parameters}
        else:
            raise TikHubRequestError("invalid_request", "TikHub endpoint method is unsupported")
        try:
            response = self._client.request(
                endpoint.method,
                f"{self._base_url}{endpoint.path}",
                headers={"Authorization": f"Bearer {self._api_key}"},
                timeout=self._timeout,
                **request_data,
            )
        except httpx2.TransportError as exc:
            raise TikHubRequestError(
                "network_error",
                "TikHub transport is unavailable",
            ) from exc

        self._raise_for_status(response)
        content_length = response.headers.get("Content-Length")
        if content_length is not None:
            try:
                if int(content_length) > self._max_response_bytes:
                    raise TikHubRequestError(
                        "response_too_large",
                        "TikHub response exceeded the configured size limit",
                    )
            except ValueError:
                pass
        if len(response.content) > self._max_response_bytes:
            raise TikHubRequestError(
                "response_too_large",
                "TikHub response exceeded the configured size limit",
            )
        try:
            payload = response.json()
        except ValueError as exc:
            raise TikHubRequestError(
                "schema_mismatch",
                "TikHub response is not valid JSON",
            ) from exc
        if not isinstance(payload, Mapping):
            raise TikHubRequestError(
                "schema_mismatch",
                "TikHub response must be an object",
            )
        return dict(payload)

    @staticmethod
    def _raise_for_status(response: httpx2.Response) -> None:
        status_code = response.status_code
        if status_code < 400:
            return
        retry_after = TikHubHttpTransport._retry_after(response)
        if status_code == 401:
            raise TikHubRequestError(
                "authentication_error",
                "TikHub credentials were rejected",
                status_code=status_code,
            )
        if status_code == 403:
            raise TikHubRequestError(
                "permission_error",
                "TikHub permission was denied",
                status_code=status_code,
            )
        if status_code == 429:
            raise TikHubRequestError(
                "rate_limited",
                "TikHub rate limit was exceeded",
                status_code=status_code,
                retry_after_seconds=retry_after,
            )
        if status_code >= 500:
            raise TikHubRequestError(
                "provider_unavailable",
                "TikHub returned a transient server error",
                status_code=status_code,
                retry_after_seconds=retry_after,
            )
        raise TikHubRequestError(
            "invalid_request",
            "TikHub rejected the request",
            status_code=status_code,
        )

    @staticmethod
    def _retry_after(response: httpx2.Response) -> float | None:
        value = response.headers.get("Retry-After")
        if value is None:
            return None
        try:
            seconds = float(value)
        except ValueError:
            return None
        return seconds if math.isfinite(seconds) and seconds >= 0 else None


class TikHubAdapter:
    def __init__(
        self,
        transport: TikHubTransport,
        *,
        runner: GovernedJobRunner,
        clock: Clock = utc_now,
        page_mapper: PageMapper | None = None,
    ) -> None:
        self._transport = transport
        self._runner = runner
        self._clock = clock
        self._page_mapper = page_mapper or self._default_page_mapper
        self._health = health_snapshot(
            provider="tikhub",
            status="degraded" if transport.api_key_present else "unavailable",
            checked_at=self._clock(),
            error_code="not_checked" if transport.api_key_present else "missing_credentials",
            message=(
                "TikHub has not been checked"
                if transport.api_key_present
                else "TikHub credentials are unavailable"
            ),
        )

    def health(self) -> ProviderHealthSnapshot:
        return self._health

    def fetch_live(
        self,
        *,
        workspace_id: uuid.UUID,
        selection: ProviderSelection,
        endpoint_key: str,
        parameters: dict[str, Any],
        permit: LiveCallPermit,
        budget_idempotency_key: str,
    ) -> TikHubPageResult:
        endpoint = self._validate_live_call(selection, endpoint_key, permit)
        summary = {
            "endpoint_key": endpoint.key,
            "parameter_keys": sorted(parameters),
            "confirmation_id": permit.confirmation_id,
            "pricing_checked_at": permit.pricing_checked_at.isoformat(),
            "quoted_cost": {
                "amount": str(permit.quoted_cost.amount),
                "unit": permit.quoted_cost.unit,
            },
            "spend_cap": {
                "amount": str(permit.spend_cap.amount),
                "unit": permit.spend_cap.unit,
            },
        }
        captured_page: TikHubPageResult | None = None

        def invoke() -> ProviderResult:
            nonlocal captured_page
            try:
                payload = self._transport.request(endpoint, parameters)
                page = self._page_mapper(endpoint, payload, self._clock())
            except TikHubRequestError as exc:
                self._record_error(exc)
                raise
            except (TypeError, ValueError) as exc:
                error = TikHubRequestError(
                    "schema_mismatch",
                    "TikHub response schema is invalid",
                )
                self._record_error(error)
                raise error from exc

            envelope = page.result.envelope.model_copy(
                update={
                    "parameters_summary": summary,
                    "estimated_cost": permit.quoted_cost,
                    "actual_cost": permit.quoted_cost,
                }
            )
            result = page.result.model_copy(update={"envelope": envelope})
            captured_page = page.model_copy(update={"result": result})
            return result

        self._runner.run(
            GovernedProviderCall(
                workspace_id=workspace_id,
                selection=selection,
                parameters_summary=summary,
                budget_idempotency_key=budget_idempotency_key,
                invoke=invoke,
            )
        )
        if captured_page is None:
            raise RuntimeError("TikHub runner completed without a page result")
        self._health = health_snapshot(
            provider="tikhub",
            status="healthy",
            checked_at=self._clock(),
        )
        return captured_page

    def _validate_live_call(
        self,
        selection: ProviderSelection,
        endpoint_key: str,
        permit: LiveCallPermit,
    ) -> TikHubEndpoint:
        try:
            endpoint = endpoint_by_key(endpoint_key)
        except LookupError as exc:
            raise ValueError("endpoint is not registered") from exc
        if permit.endpoint_key != endpoint.key:
            raise ValueError("endpoint does not match live call permit")
        if not self._transport.api_key_present or not selection.credentials_available:
            raise ValueError("credentials are not available")
        if not selection.requires_credentials:
            raise ValueError("selection does not require credentials")
        if selection.provider != "tikhub":
            raise ValueError("selection provider does not match TikHub")
        if selection.tool_id is not None:
            raise ValueError("selection must use the fixed TikHub adapter")
        if selection.platform != endpoint.platform or selection.capability != endpoint.capability:
            raise ValueError("selection does not match endpoint capability")
        if selection.health_status == "unavailable":
            raise ValueError("selection health is unavailable")
        age = self._clock() - permit.pricing_checked_at
        if age < timedelta(0) or age > timedelta(minutes=15):
            raise ValueError("price quote must be current within fifteen minutes")
        if permit.quoted_cost.unit != permit.spend_cap.unit:
            raise ValueError("quoted cost and spend cap unit must match")
        if permit.quoted_cost.amount > permit.spend_cap.amount:
            raise ValueError("quoted cost exceeds spend cap")
        if (
            selection.estimated_cost_amount != permit.quoted_cost.amount
            or selection.estimated_cost_unit != permit.quoted_cost.unit
        ):
            raise ValueError("selection cost does not match quoted cost")
        return endpoint

    def _default_page_mapper(
        self,
        endpoint: TikHubEndpoint,
        payload: dict[str, Any],
        collected_at: datetime,
    ) -> TikHubPageResult:
        request_id = payload.get("request_id")
        if not isinstance(request_id, str) or not request_id.strip():
            raise ValueError("request_id is required")
        return TikHubPageResult(
            result=ProviderResult(
                envelope=ProviderEnvelope(
                    provider="tikhub",
                    platform=endpoint.platform,
                    capability=endpoint.capability,
                    schema_version="tikhub-phase0-v1",
                    request_id=request_id.strip(),
                    collected_at=collected_at,
                    raw_payload_reference=f"tikhub://request/{request_id.strip()}",
                )
            ),
            raw_payload=payload,
        )

    def _record_error(self, error: TikHubRequestError) -> None:
        unavailable_codes = {"authentication_error", "permission_error", "missing_credentials"}
        status: ProviderHealthStatus = (
            "unavailable" if error.error_code in unavailable_codes else "degraded"
        )
        self._health = health_snapshot(
            provider="tikhub",
            status=status,
            checked_at=self._clock(),
            error_code=error.error_code,
            message=error.message,
        )
