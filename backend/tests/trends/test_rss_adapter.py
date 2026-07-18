from datetime import UTC, datetime
from pathlib import Path

import httpx2

from pir.trends.rss import RSSAdapter

FIXTURE_DIR = Path("backend/tests/fixtures/trends")
FIXED_NOW = datetime(2026, 7, 18, 8, 0, tzinfo=UTC)


def test_rss_adapter_prefers_guid_and_normalizes_published_times() -> None:
    xml = (FIXTURE_DIR / "sample_feed.xml").read_bytes()

    def handler(request: httpx2.Request) -> httpx2.Response:
        assert request.url.params["source_key"] == "example-rss"
        return httpx2.Response(200, content=xml, headers={"content-type": "application/rss+xml"})

    client = httpx2.Client(transport=httpx2.MockTransport(handler))
    adapter = RSSAdapter(
        client=client,
        endpoint="https://rss.test/example.xml",
        clock=lambda: FIXED_NOW,
    )

    result = adapter.fetch_latest("example-rss")

    assert [candidate.external_id for candidate in result.candidates] == [
        "rss-guid-001",
        "https://example.com/rss/without-date",
    ]
    assert result.candidates[0].observed_at == datetime(2026, 7, 18, 8, 30, tzinfo=UTC)
    assert result.candidates[0].provider_fields["published_at"] == "2026-07-18T08:30:00+00:00"
    assert result.candidates[0].provider_fields["observation_hash"]
    assert result.candidates[1].observed_at == FIXED_NOW
    assert result.candidates[1].provider_fields["published_at"] is None
    assert result.warnings == []


def test_atom_adapter_falls_back_to_content_hash_when_id_and_url_are_missing() -> None:
    xml = b"""<?xml version="1.0" encoding="UTF-8"?>
    <feed xmlns="http://www.w3.org/2005/Atom">
      <title>Example Atom</title>
      <entry>
        <title>Atom item without id or link</title>
        <summary>Stable atom content.</summary>
        <updated>2026-07-18T16:00:00+08:00</updated>
      </entry>
    </feed>
    """

    def handler(_: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(200, content=xml)

    client = httpx2.Client(transport=httpx2.MockTransport(handler))
    adapter = RSSAdapter(
        client=client,
        endpoint="https://rss.test/example.atom",
        clock=lambda: FIXED_NOW,
    )

    result = adapter.fetch_latest("example-atom")

    candidate = result.candidates[0]
    assert len(candidate.external_id or "") == 64
    assert candidate.provider_fields["id_source"] == "content_hash"
    assert candidate.observed_at == datetime(2026, 7, 18, 8, 0, tzinfo=UTC)


def test_rss_adapter_skips_malformed_entry_and_keeps_valid_entry() -> None:
    xml = b"""<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0">
      <channel>
        <item>
          <link>https://example.com/missing-title</link>
        </item>
        <item>
          <guid>valid-guid</guid>
          <title>Valid entry</title>
        </item>
      </channel>
    </rss>
    """

    def handler(_: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(200, content=xml)

    client = httpx2.Client(transport=httpx2.MockTransport(handler))
    adapter = RSSAdapter(
        client=client,
        endpoint="https://rss.test/example.xml",
        clock=lambda: FIXED_NOW,
    )

    result = adapter.fetch_latest("example-rss")

    assert [candidate.external_id for candidate in result.candidates] == ["valid-guid"]
    assert result.warnings == ["item[0]:title is required"]
