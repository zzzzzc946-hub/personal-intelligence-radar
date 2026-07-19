import hashlib
import json
from collections.abc import Mapping
from datetime import datetime

import httpx2

from pir.core.contracts import EventCandidate, ProviderEnvelope, ProviderResult
from pir.trends.protocol import Clock, utc_now
from pir.trends.trendradar import _parse_utc_datetime


def _text(value: object) -> str | None:
    return value.strip() if isinstance(value, str) and value.strip() else None


def _observation_hash(
    *,
    source_key: str,
    source_id: str,
    title: str,
    url: str | None,
    published_at: datetime | None,
) -> str:
    payload = {
        "source_id": source_id,
        "source_key": source_key,
        "title": title,
        "url": url,
        "published_at": published_at.isoformat() if published_at else None,
    }
    encoded = json.dumps(payload, ensure_ascii=True, sort_keys=True).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


class NewsNowAdapter:
    def __init__(
        self,
        client: httpx2.Client,
        endpoint: str,
        *,
        clock: Clock = utc_now,
        timeout_seconds: float = 10.0,
        response_size_limit: int = 2_000_000,
    ) -> None:
        self._client = client
        self._endpoint = endpoint
        self._clock = clock
        self._timeout = httpx2.Timeout(timeout_seconds)
        self._response_size_limit = response_size_limit

    def fetch_latest(self, source_key: str, limit: int = 50) -> ProviderResult:
        collected_at = self._clock()
        envelope_kwargs = {
            "provider": "newsnow",
            "platform": "newsnow",
            "capability": "public-news",
            "schema_version": "newsnow-v1",
            "collected_at": collected_at,
            "parameters_summary": {"source_key": source_key, "limit": limit},
            "raw_payload_reference": f"newsnow://{source_key}/{collected_at.isoformat()}",
        }
        try:
            response = self._client.get(
                self._endpoint,
                params={"source_key": source_key, "limit": limit},
                timeout=self._timeout,
            )
        except httpx2.TransportError:
            return ProviderResult(
                envelope=ProviderEnvelope(**envelope_kwargs),
                warnings=["newsnow_unavailable:transport_error"],
            )
        if response.status_code >= 400:
            return ProviderResult(
                envelope=ProviderEnvelope(**envelope_kwargs),
                warnings=[f"newsnow_unavailable:http_{response.status_code}"],
            )
        if len(response.content) > self._response_size_limit:
            return ProviderResult(
                envelope=ProviderEnvelope(**envelope_kwargs),
                warnings=["response_too_large"],
            )
        try:
            payload = response.json()
        except (ValueError, json.JSONDecodeError):
            return ProviderResult(
                envelope=ProviderEnvelope(**envelope_kwargs),
                warnings=["schema_error:invalid_json"],
            )
        if not isinstance(payload, Mapping):
            return ProviderResult(
                envelope=ProviderEnvelope(**envelope_kwargs),
                warnings=["schema_error:object_required"],
            )

        try:
            collected_at = _parse_utc_datetime(
                payload.get("collected_at", collected_at.isoformat()),
                "collected_at",
            )
        except ValueError:
            return ProviderResult(
                envelope=ProviderEnvelope(**envelope_kwargs),
                warnings=["schema_error:collected_at"],
            )
        envelope_kwargs["collected_at"] = collected_at
        envelope_kwargs["raw_payload_reference"] = (
            _text(payload.get("raw_payload_reference")) or envelope_kwargs["raw_payload_reference"]
        )
        items = payload.get("items")
        if not isinstance(items, list):
            return ProviderResult(
                envelope=ProviderEnvelope(**envelope_kwargs),
                warnings=["schema_error:items"],
            )

        candidates: list[EventCandidate] = []
        warnings: list[str] = []
        for index, item in enumerate(items[:limit]):
            try:
                candidate = self._map_item(item, source_key, index + 1, collected_at)
            except ValueError as exc:
                warnings.append(f"item[{index}]:{exc}")
                continue
            candidates.append(candidate)
        return ProviderResult(
            envelope=ProviderEnvelope(**envelope_kwargs),
            candidates=candidates,
            warnings=warnings,
        )

    @staticmethod
    def _map_item(
        item: object,
        source_key: str,
        fallback_rank: int,
        collected_at: datetime,
    ) -> EventCandidate:
        if not isinstance(item, Mapping):
            raise ValueError("object required")
        title = _text(item.get("title"))
        if title is None:
            raise ValueError("title is required")
        url = _text(item.get("url"))
        source_id = _text(item.get("id")) or _text(item.get("source_id")) or url
        published_value = item.get("published_at")
        if published_value is None:
            published_value = item.get("pubDate")
        published_at = None
        if published_value is not None:
            published_at = _parse_utc_datetime(published_value, "published_at")
        source_id = source_id or _observation_hash(
            source_key=source_key,
            source_id="",
            title=title,
            url=url,
            published_at=published_at,
        )
        rank = item.get("rank", fallback_rank)
        if not isinstance(rank, int):
            raise ValueError("rank must be an integer")
        observation_hash = _observation_hash(
            source_key=source_key,
            source_id=source_id,
            title=title,
            url=url,
            published_at=published_at,
        )
        return EventCandidate(
            external_id=source_id,
            title=title,
            summary=_text(item.get("summary")),
            source_url=url,
            observed_at=published_at or collected_at,
            provider_fields={
                "source_key": source_key,
                "source_id": source_id,
                "source_rank": rank,
                "published_at": published_at.isoformat() if published_at else None,
                "observation_hash": observation_hash,
            },
        )
