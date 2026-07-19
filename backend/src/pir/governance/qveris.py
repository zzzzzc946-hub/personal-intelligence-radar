import math
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

import httpx2
from pydantic import BaseModel, ConfigDict

from pir.core.contracts import CostAmount, ProviderEnvelope, ProviderResult
from pir.governance.health import ProviderHealthSnapshot, health_snapshot
from pir.governance.schemas import CapabilityDescriptor, ProviderHealthStatus

Clock = Callable[[], datetime]


def utc_now() -> datetime:
    return datetime.now(UTC)


class UsageSummary(BaseModel):
    model_config = ConfigDict(frozen=True, strict=True)

    credits_spent: Decimal | None = None
    credits_remaining: Decimal | None = None
    unit: str | None = None
    warnings: list[str]


class QVerisAdapter:
    def __init__(
        self,
        client: httpx2.Client,
        *,
        api_key: str | None,
        base_url: str = "https://api.qveris.example/api/v1",
        clock: Clock = utc_now,
        timeout_seconds: float = 10.0,
    ) -> None:
        self._client = client
        self._api_key = api_key.strip() if api_key and api_key.strip() else None
        self._base_url = base_url.rstrip("/")
        self._clock = clock
        if not math.isfinite(timeout_seconds) or not 0.1 <= timeout_seconds <= 30.0:
            raise ValueError("timeout_seconds must be finite and between 0.1 and 30")
        self._timeout = httpx2.Timeout(timeout_seconds)
        self._health = health_snapshot(
            provider="qveris",
            status="unavailable" if self._api_key is None else "degraded",
            checked_at=self._clock(),
            error_code="missing_credentials" if self._api_key is None else "not_checked",
            message=(
                "QVeris credentials are not configured"
                if self._api_key is None
                else "QVeris has not been checked"
            ),
        )

    def health(self) -> ProviderHealthSnapshot:
        return self._health

    def discover(self, query: str) -> list[CapabilityDescriptor]:
        payload = self._request("POST", "/search", json={"query": query})
        if payload is None:
            return []
        try:
            descriptors = self._parse_tools(payload)
        except (TypeError, ValueError):
            self._degrade("schema_mismatch", "QVeris capability schema is invalid")
            return []
        self._mark_healthy()
        return descriptors

    def inspect(self, tool_ids: list[str]) -> list[CapabilityDescriptor]:
        payload = self._request("POST", "/tools/by-ids", json={"tool_ids": tool_ids})
        if payload is None:
            return []
        try:
            descriptors = self._parse_tools(payload)
        except (TypeError, ValueError):
            self._degrade("schema_mismatch", "QVeris capability schema is invalid")
            return []
        self._mark_healthy()
        return descriptors

    def call(self, tool_id: str, parameters: dict[str, Any]) -> ProviderResult:
        collected_at = self._clock()
        payload = self._request(
            "POST",
            "/tools/execute",
            json={"tool_id": tool_id, "parameters": parameters},
        )
        if payload is None:
            return self._degraded_result(tool_id, parameters, collected_at)
        try:
            request_id = self._required_text(payload.get("request_id"), "request_id")
            platform = self._required_text(payload.get("platform"), "platform")
            capability = self._required_text(payload.get("capability"), "capability")
            raw_reference = self._required_text(
                payload.get("raw_payload_reference"),
                "raw_payload_reference",
            )
            estimated_cost = self._parse_cost(payload.get("estimated_cost"))
            actual_cost = self._parse_cost(payload.get("actual_cost"))
            result = ProviderResult(
                envelope=ProviderEnvelope(
                    provider="qveris",
                    platform=platform,
                    capability=capability,
                    schema_version="qveris-v1",
                    request_id=request_id,
                    collected_at=collected_at,
                    parameters_summary={"tool_id": tool_id, "parameter_keys": sorted(parameters)},
                    raw_payload_reference=raw_reference,
                    estimated_cost=estimated_cost,
                    actual_cost=actual_cost,
                )
            )
        except (TypeError, ValueError):
            self._degrade("schema_mismatch", "QVeris execution schema is invalid")
            return self._degraded_result(tool_id, parameters, collected_at)
        self._mark_healthy()
        return result

    def usage(self) -> UsageSummary:
        if self._api_key is None:
            self._missing_credentials()
            return UsageSummary(
                warnings=["qveris_unavailable:missing_credentials"],
            )
        usage_payload = self._request("GET", "/auth/usage/history/v2/summary")
        if usage_payload is None:
            return UsageSummary(warnings=[self._health_warning()])
        try:
            usage_unit = self._required_text(usage_payload.get("unit"), "usage unit")
            spent = self._decimal(usage_payload.get("credits_spent"), "credits_spent")
        except (TypeError, ValueError):
            self._degrade("schema_mismatch", "QVeris usage schema is invalid")
            return UsageSummary(warnings=[self._health_warning()])
        credits_payload = self._request("GET", "/auth/credits")
        if credits_payload is None:
            return UsageSummary(
                credits_spent=spent,
                unit=usage_unit,
                warnings=[self._health_warning()],
            )
        try:
            credits_unit = self._required_text(credits_payload.get("unit"), "credits unit")
            if usage_unit != credits_unit:
                raise ValueError("usage and credits units differ")
            remaining = self._decimal(credits_payload.get("credits"), "credits")
        except (TypeError, ValueError):
            self._degrade("schema_mismatch", "QVeris usage schema is invalid")
            return UsageSummary(
                credits_spent=spent,
                unit=usage_unit,
                warnings=[self._health_warning()],
            )
        self._mark_healthy()
        return UsageSummary(
            credits_spent=spent,
            credits_remaining=remaining,
            unit=usage_unit,
            warnings=[],
        )

    def _request(
        self,
        method: str,
        path: str,
        *,
        json: dict[str, Any] | None = None,
    ) -> Mapping[str, Any] | None:
        if self._api_key is None:
            self._missing_credentials()
            return None
        try:
            response = self._client.request(
                method,
                f"{self._base_url}{path}",
                headers={"Authorization": f"Bearer {self._api_key}"},
                json=json,
                timeout=self._timeout,
            )
        except httpx2.TransportError:
            self._degrade("transport_error", "QVeris transport is unavailable")
            return None
        if response.status_code == 401:
            self._degrade(
                "invalid_credentials",
                "QVeris credentials were rejected",
                status="unavailable",
            )
            return None
        if response.status_code == 429:
            self._degrade("quota_exhausted", "QVeris quota is exhausted")
            return None
        if response.status_code >= 400:
            self._degrade("http_error", "QVeris returned an unsuccessful response")
            return None
        try:
            payload = response.json()
        except ValueError:
            self._degrade("schema_mismatch", "QVeris response is not valid JSON")
            return None
        if not isinstance(payload, Mapping):
            self._degrade("schema_mismatch", "QVeris response must be an object")
            return None
        return payload

    def _parse_tools(self, payload: Mapping[str, Any]) -> list[CapabilityDescriptor]:
        tools = payload.get("tools")
        if not isinstance(tools, list):
            raise ValueError("tools must be a list")
        return [self._parse_tool(tool) for tool in tools]

    def _parse_tool(self, value: object) -> CapabilityDescriptor:
        if not isinstance(value, Mapping):
            raise ValueError("tool must be an object")
        cost = value.get("estimated_cost")
        amount: Decimal | None = None
        unit: str | None = None
        if cost is not None:
            parsed = self._parse_cost(cost)
            amount = parsed.amount
            unit = parsed.unit
        return CapabilityDescriptor(
            provider="qveris",
            tool_id=self._required_text(value.get("id"), "tool id"),
            platform=self._required_text(value.get("platform"), "platform"),
            capability=self._required_text(value.get("capability"), "capability"),
            health_status="healthy",
            estimated_cost_amount=amount,
            estimated_cost_unit=unit,
            requires_credentials=True,
            credentials_available=self._api_key is not None,
        )

    def _parse_cost(self, value: object) -> CostAmount:
        if not isinstance(value, Mapping):
            raise ValueError("cost must be an object")
        return CostAmount(
            amount=self._decimal(value.get("amount"), "cost amount"),
            unit=self._required_text(value.get("unit"), "cost unit"),
        )

    @staticmethod
    def _required_text(value: object, field: str) -> str:
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{field} is required")
        return value.strip()

    @staticmethod
    def _decimal(value: object, field: str) -> Decimal:
        if isinstance(value, float) or isinstance(value, bool):
            raise ValueError(f"{field} must not be a float")
        if not isinstance(value, (str, int, Decimal)):
            raise ValueError(f"{field} must be decimal-compatible")
        try:
            amount = Decimal(value)
        except InvalidOperation as exc:
            raise ValueError(f"{field} is invalid") from exc
        if not amount.is_finite() or amount < Decimal("0"):
            raise ValueError(f"{field} must be finite and non-negative")
        exponent = amount.as_tuple().exponent
        if not isinstance(exponent, int) or exponent < -8:
            raise ValueError(f"{field} exceeds eight decimal places")
        integer_digits = max(len(amount.as_tuple().digits) + exponent, 0)
        if len(amount.as_tuple().digits) > 20 or integer_digits > 12:
            raise ValueError(f"{field} exceeds Numeric(20,8)")
        return amount

    def _degraded_result(
        self,
        tool_id: str,
        parameters: dict[str, Any],
        collected_at: datetime,
    ) -> ProviderResult:
        return ProviderResult(
            envelope=ProviderEnvelope(
                provider="qveris",
                platform="qveris",
                capability="dynamic-call",
                schema_version="qveris-v1",
                collected_at=collected_at,
                parameters_summary={"tool_id": tool_id, "parameter_keys": sorted(parameters)},
                raw_payload_reference=f"qveris://unavailable/{tool_id}/{collected_at.isoformat()}",
            ),
            warnings=[self._health_warning()],
        )

    def _missing_credentials(self) -> None:
        self._degrade(
            "missing_credentials",
            "QVeris credentials are not configured",
            status="unavailable",
        )

    def _degrade(
        self,
        error_code: str,
        message: str,
        *,
        status: ProviderHealthStatus = "degraded",
    ) -> None:
        self._health = health_snapshot(
            provider="qveris",
            status=status,
            checked_at=self._clock(),
            error_code=error_code,
            message=message,
        )

    def _mark_healthy(self) -> None:
        self._health = health_snapshot(
            provider="qveris",
            status="healthy",
            checked_at=self._clock(),
        )

    def _health_warning(self) -> str:
        status = "unavailable" if self._health.status == "unavailable" else "degraded"
        return f"qveris_{status}:{self._health.error_code or 'unknown'}"
