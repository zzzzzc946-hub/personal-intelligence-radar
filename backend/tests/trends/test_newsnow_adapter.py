import json
from datetime import UTC, datetime
from pathlib import Path

import httpx2

from pir.trends.newsnow import NewsNowAdapter

FIXTURE_DIR = Path("backend/tests/fixtures/trends")
FIXED_NOW = datetime(2026, 7, 18, 8, 0, tzinfo=UTC)


def load_fixture() -> dict[str, object]:
    return json.loads((FIXTURE_DIR / "newsnow_response.json").read_text(encoding="utf-8"))


def test_newsnow_adapter_preserves_source_fields_and_observation_hash() -> None:
    payload = load_fixture()

    def handler(request: httpx2.Request) -> httpx2.Response:
        assert request.url.path == "/api/feed"
        assert request.url.params["source_key"] == "global"
        assert request.url.params["limit"] == "20"
        return httpx2.Response(200, json=payload)

    client = httpx2.Client(transport=httpx2.MockTransport(handler))
    adapter = NewsNowAdapter(
        client=client,
        endpoint="https://newsnow.test/api/feed",
        clock=lambda: FIXED_NOW,
    )

    result = adapter.fetch_latest("global", limit=20)

    assert result.envelope.collected_at == datetime(2026, 7, 18, 8, 0, tzinfo=UTC)
    assert [candidate.external_id for candidate in result.candidates] == ["news-001", "news-002"]
    assert [candidate.provider_fields["source_rank"] for candidate in result.candidates] == [2, 4]
    assert result.candidates[0].source_url == "https://example.com/news/public-signal"
    assert result.candidates[0].provider_fields["published_at"] == "2026-07-18T07:30:00+00:00"
    assert len(result.candidates[0].provider_fields["observation_hash"]) == 64
    assert result.candidates[1].provider_fields["published_at"] is None
    assert result.warnings == []


def test_newsnow_adapter_skips_malformed_items_and_keeps_valid_items() -> None:
    payload = load_fixture()
    items = payload["items"]
    assert isinstance(items, list)
    items.insert(0, {"id": "broken", "rank": 1, "url": "https://example.com/broken"})

    def handler(_: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(200, json=payload)

    client = httpx2.Client(transport=httpx2.MockTransport(handler))
    adapter = NewsNowAdapter(
        client=client,
        endpoint="https://newsnow.test/api/feed",
        clock=lambda: FIXED_NOW,
    )

    result = adapter.fetch_latest("global")

    assert [candidate.external_id for candidate in result.candidates] == ["news-001", "news-002"]
    assert result.warnings == ["item[0]:title is required"]


def test_newsnow_adapter_rejects_oversized_response_without_external_side_effects() -> None:
    requests = 0

    def handler(_: httpx2.Request) -> httpx2.Response:
        nonlocal requests
        requests += 1
        return httpx2.Response(200, content=b"x" * 101)

    client = httpx2.Client(transport=httpx2.MockTransport(handler))
    adapter = NewsNowAdapter(
        client=client,
        endpoint="https://newsnow.test/api/feed",
        response_size_limit=100,
        clock=lambda: FIXED_NOW,
    )

    result = adapter.fetch_latest("global")

    assert requests == 1
    assert result.candidates == []
    assert result.warnings == ["response_too_large"]
