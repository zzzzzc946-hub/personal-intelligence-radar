import hashlib
import json
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from xml.etree import ElementTree

import httpx2

from pir.core.contracts import EventCandidate, ProviderEnvelope, ProviderResult
from pir.trends.newsnow import _observation_hash, _text
from pir.trends.protocol import Clock, utc_now
from pir.trends.trendradar import _parse_utc_datetime


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _child_text(element: ElementTree.Element, names: set[str]) -> str | None:
    for child in element:
        if _local_name(child.tag) in names:
            value = child.text
            if value and value.strip():
                return value.strip()
    return None


def _link(element: ElementTree.Element) -> str | None:
    for child in element:
        if _local_name(child.tag) != "link":
            continue
        href = _text(child.attrib.get("href"))
        if href:
            return href
        value = _text(child.text)
        if value:
            return value
    return None


def _parse_published(value: str | None) -> datetime | None:
    if value is None:
        return None
    try:
        if "T" in value:
            return _parse_utc_datetime(value, "published_at")
        parsed = parsedate_to_datetime(value)
    except (TypeError, ValueError, OverflowError):
        return None
    if parsed.tzinfo is None:
        return None
    return parsed.astimezone(UTC)


class RSSAdapter:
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
        envelope = ProviderEnvelope(
            provider="rss",
            platform="rss",
            capability="feed-poll",
            schema_version="rss-atom-v1",
            collected_at=collected_at,
            parameters_summary={"source_key": source_key, "limit": limit},
            raw_payload_reference=f"rss://{source_key}/{collected_at.isoformat()}",
        )
        try:
            response = self._client.get(
                self._endpoint,
                params={"source_key": source_key, "limit": limit},
                timeout=self._timeout,
            )
        except httpx2.TransportError:
            return ProviderResult(envelope=envelope, warnings=["rss_unavailable:transport_error"])
        if response.status_code >= 400:
            return ProviderResult(
                envelope=envelope,
                warnings=[f"rss_unavailable:http_{response.status_code}"],
            )
        if len(response.content) > self._response_size_limit:
            return ProviderResult(envelope=envelope, warnings=["response_too_large"])
        try:
            root = ElementTree.fromstring(response.content)
        except ElementTree.ParseError:
            return ProviderResult(envelope=envelope, warnings=["schema_error:invalid_xml"])

        entries = [
            element for element in root.iter() if _local_name(element.tag) in {"item", "entry"}
        ][:limit]
        candidates: list[EventCandidate] = []
        warnings: list[str] = []
        for index, entry in enumerate(entries, start=1):
            try:
                candidates.append(self._map_entry(entry, source_key, index, collected_at))
            except ValueError as exc:
                warnings.append(f"item[{index - 1}]:{exc}")
        return ProviderResult(envelope=envelope, candidates=candidates, warnings=warnings)

    @staticmethod
    def _map_entry(
        entry: ElementTree.Element,
        source_key: str,
        rank: int,
        collected_at: datetime,
    ) -> EventCandidate:
        title = _child_text(entry, {"title"})
        if title is None:
            raise ValueError("title is required")
        summary = _child_text(entry, {"description", "summary", "content"})
        url = _link(entry)
        source_id = _child_text(entry, {"guid", "id"})
        published_raw = _child_text(entry, {"pubDate", "published", "updated", "date"})
        published_at = _parse_published(published_raw)
        if published_raw is not None and published_at is None:
            raise ValueError("published_at is invalid")
        if source_id is not None:
            id_source = "guid"
        elif url is not None:
            source_id = url
            id_source = "url"
        else:
            content = json.dumps(
                {
                    "source_key": source_key,
                    "title": title,
                    "summary": summary,
                    "published_at": published_at.isoformat() if published_at else None,
                },
                ensure_ascii=True,
                sort_keys=True,
            ).encode("utf-8")
            source_id = hashlib.sha256(content).hexdigest()
            id_source = "content_hash"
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
            summary=summary,
            source_url=url,
            observed_at=published_at or collected_at,
            provider_fields={
                "source_key": source_key,
                "source_id": source_id,
                "id_source": id_source,
                "source_rank": rank,
                "published_at": published_at.isoformat() if published_at else None,
                "observation_hash": observation_hash,
            },
        )
