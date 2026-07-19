import json
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx2

from pir.core.contracts import EventCandidate, ProviderEnvelope, ProviderResult
from pir.trends.protocol import Clock, SidecarHealth, TrendAdapter, utc_now


def _parse_utc_datetime(value: object, field_name: str) -> datetime:
    if not isinstance(value, str) or not value:
        raise ValueError(f"{field_name} is required")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{field_name} must be an ISO datetime") from exc
    if parsed.tzinfo is None:
        raise ValueError(f"{field_name} must include a timezone")
    return parsed.astimezone(UTC)


def _optional_string(value: object) -> str | None:
    return value if isinstance(value, str) else None


def _payload_to_result(
    payload: Mapping[str, Any],
    source_key: str,
    clock: Clock,
) -> ProviderResult:
    observed_at_value = payload.get("observed_at")
    items = payload.get("items")
    if not isinstance(items, list):
        raise ValueError("items must be a list")

    collected_at = _parse_utc_datetime(
        payload.get("collected_at", clock().isoformat()),
        "collected_at",
    )
    candidates: list[EventCandidate] = []
    for item in items:
        if not isinstance(item, Mapping):
            raise ValueError("trend item must be an object")
        title = item.get("title")
        if not isinstance(title, str) or not title.strip():
            raise ValueError("title is required")
        item_observed_at = item.get("observed_at", observed_at_value)
        observed_at = _parse_utc_datetime(item_observed_at, "observed_at")
        rank = item.get("rank")
        source_item_id = _optional_string(item.get("source_item_id"))
        provider_fields: dict[str, Any] = {"source_key": source_key}
        if rank is not None:
            if not isinstance(rank, int):
                raise ValueError("rank must be an integer")
            provider_fields["source_rank"] = rank
        if source_item_id is not None:
            provider_fields["source_item_id"] = source_item_id
        candidates.append(
            EventCandidate(
                external_id=source_item_id,
                title=title.strip(),
                summary=_optional_string(item.get("summary")),
                category=_optional_string(item.get("category")),
                observed_at=observed_at,
                source_url=_optional_string(item.get("url")),
                provider_fields=provider_fields,
            )
        )

    provider = _optional_string(payload.get("provider")) or "trendradar"
    platform = _optional_string(payload.get("platform")) or "cross-platform"
    capability = _optional_string(payload.get("capability")) or "trend-monitoring"
    schema_version = _optional_string(payload.get("schema_version")) or "trendradar-mcp-v1"
    request_id = _optional_string(payload.get("request_id"))
    raw_reference = (
        _optional_string(payload.get("raw_payload_reference"))
        or f"trendradar://{source_key}/{collected_at.isoformat()}"
    )
    return ProviderResult(
        envelope=ProviderEnvelope(
            provider=provider,
            platform=platform,
            capability=capability,
            schema_version=schema_version,
            request_id=request_id,
            collected_at=collected_at,
            parameters_summary={"source_key": source_key},
            raw_payload_reference=raw_reference,
        ),
        candidates=candidates,
    )


class TrendRadarAdapter:
    def __init__(
        self,
        client: httpx2.Client,
        endpoint: str,
        *,
        health_endpoint: str | None = None,
        clock: Clock = utc_now,
        timeout_seconds: float = 10.0,
    ) -> None:
        self._client = client
        self._endpoint = endpoint
        self._health_endpoint = health_endpoint or f"{endpoint.rstrip('/')}/health"
        self._clock = clock
        self._timeout = httpx2.Timeout(timeout_seconds)

    def fetch_latest(self, source_key: str, limit: int = 50) -> ProviderResult:
        payload, error_code = self._get_json(
            self._endpoint,
            params={"source_key": source_key, "limit": limit},
        )
        if error_code is not None:
            return self._unavailable_result(source_key, error_code)
        if payload is None:
            return self._unavailable_result(source_key, "empty_response")
        return _payload_to_result(payload, source_key, self._clock)

    def health(self) -> SidecarHealth:
        payload, error_code = self._get_json(self._health_endpoint)
        if error_code is not None or payload is None:
            return SidecarHealth(
                provider="trendradar",
                status="unavailable",
                checked_at=self._clock(),
                error_code=error_code or "empty_response",
            )
        status = payload.get("status")
        if status not in {"healthy", "degraded", "unavailable"}:
            return SidecarHealth(
                provider="trendradar",
                status="degraded",
                checked_at=self._clock(),
                error_code="schema_error",
            )
        checked_at_value = payload.get("checked_at", self._clock().isoformat())
        try:
            checked_at = _parse_utc_datetime(checked_at_value, "checked_at")
        except ValueError:
            return SidecarHealth(
                provider="trendradar",
                status="degraded",
                checked_at=self._clock(),
                error_code="schema_error",
            )
        return SidecarHealth(
            provider="trendradar",
            status=status,
            checked_at=checked_at,
            version=_optional_string(payload.get("version")),
            error_code=_optional_string(payload.get("error_code")),
        )

    def _get_json(
        self,
        url: str,
        *,
        params: dict[str, str | int] | None = None,
    ) -> tuple[dict[str, Any] | None, str | None]:
        for attempt in range(2):
            try:
                response = self._client.get(url, params=params, timeout=self._timeout)
            except httpx2.TransportError:
                if attempt == 0:
                    continue
                return None, "transport_error"
            except httpx2.HTTPError:
                return None, "http_error"

            if response.status_code in {502, 503} and attempt == 0:
                continue
            if response.status_code >= 400:
                return None, f"http_{response.status_code}"
            payload = response.json()
            if not isinstance(payload, dict):
                return None, "schema_error"
            return payload, None
        return None, "transport_error"

    def _unavailable_result(self, source_key: str, error_code: str) -> ProviderResult:
        collected_at = self._clock()
        return ProviderResult(
            envelope=ProviderEnvelope(
                provider="trendradar",
                platform="cross-platform",
                capability="trend-monitoring",
                schema_version="trendradar-mcp-v1",
                collected_at=collected_at,
                parameters_summary={"source_key": source_key},
                raw_payload_reference=f"trendradar://unavailable/{source_key}",
            ),
            warnings=[f"sidecar_unavailable:{error_code}"],
        )


class ReadOnlyTrendImport:
    def __init__(self, export_path: Path, *, clock: Clock = utc_now) -> None:
        self._export_path = export_path
        self._clock = clock

    def fetch_latest(self, source_key: str, limit: int = 50) -> ProviderResult:
        del limit
        try:
            payload = json.loads(self._export_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            return ProviderResult(
                envelope=ProviderEnvelope(
                    provider="trendradar-export",
                    platform="cross-platform",
                    capability="trend-monitoring",
                    schema_version="readonly-export-v1",
                    collected_at=self._clock(),
                    parameters_summary={"source_key": source_key},
                    raw_payload_reference=f"trendradar-export://{self._export_path.name}",
                ),
                warnings=[f"readonly_import_error:{type(exc).__name__}"],
            )
        if not isinstance(payload, dict):
            raise ValueError("read-only export must contain an object")
        return _payload_to_result(payload, source_key, self._clock)

    def health(self) -> SidecarHealth:
        return SidecarHealth(
            provider="trendradar-export",
            status="healthy",
            checked_at=self._clock(),
            version="readonly-export-v1",
        )


def is_trend_adapter(value: object) -> bool:
    return isinstance(value, TrendAdapter)
