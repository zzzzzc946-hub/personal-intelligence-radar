import json
from datetime import UTC, datetime
from pathlib import Path

import httpx2
import pytest

from pir.core.contracts import EventCandidate
from pir.trends.protocol import SidecarHealth, TrendAdapter, select_trend_adapter
from pir.trends.trendradar import ReadOnlyTrendImport, TrendRadarAdapter

FIXTURE_DIR = Path("backend/tests/fixtures/trends")
FIXED_NOW = datetime(2026, 7, 18, 8, 0, tzinfo=UTC)


def load_json(name: str) -> dict[str, object]:
    return json.loads((FIXTURE_DIR / name).read_text(encoding="utf-8"))


def test_trendradar_adapter_maps_fixture_and_preserves_source_rank() -> None:
    payload = load_json("trendradar_latest.json")

    def handler(request: httpx2.Request) -> httpx2.Response:
        assert request.url.path == "/mcp/latest"
        assert request.url.params["source_key"] == "global"
        assert request.url.params["limit"] == "50"
        return httpx2.Response(200, json=payload)

    client = httpx2.Client(transport=httpx2.MockTransport(handler))
    adapter = TrendRadarAdapter(
        client=client,
        endpoint="https://trendradar.test/mcp/latest",
        clock=lambda: FIXED_NOW,
    )

    result = adapter.fetch_latest("global")

    assert isinstance(adapter, TrendAdapter)
    assert result.envelope.provider == "trendradar"
    assert result.envelope.collected_at == datetime(2026, 7, 18, 0, 0, tzinfo=UTC)
    assert [candidate.title for candidate in result.candidates] == [
        "AI agent workflows gain developer attention",
        "Local-first tools keep expanding",
    ]
    assert all(isinstance(candidate, EventCandidate) for candidate in result.candidates)
    assert [candidate.observed_at for candidate in result.candidates] == [
        datetime(2026, 7, 18, 7, 55, tzinfo=UTC)
    ] * 2
    assert [candidate.provider_fields["source_rank"] for candidate in result.candidates] == [1, 3]


@pytest.mark.parametrize(
    "item",
    [
        {"rank": 1, "source_item_id": "missing-title", "url": "https://example.com/missing"},
        {
            "rank": 1,
            "source_item_id": "missing-time",
            "title": "Missing observation time",
        },
    ],
)
def test_trendradar_adapter_rejects_missing_required_fields(item: dict[str, object]) -> None:
    payload = load_json("trendradar_latest.json")
    payload["items"] = [item]
    if item["source_item_id"] == "missing-time":
        payload.pop("observed_at")

    requests = 0

    def handler(_: httpx2.Request) -> httpx2.Response:
        nonlocal requests
        requests += 1
        return httpx2.Response(200, json=payload)

    client = httpx2.Client(transport=httpx2.MockTransport(handler))
    adapter = TrendRadarAdapter(
        client=client,
        endpoint="https://trendradar.test/mcp/latest",
        clock=lambda: FIXED_NOW,
    )

    with pytest.raises(ValueError, match=r"title|observed_at"):
        adapter.fetch_latest("global")
    assert requests == 1


def test_trendradar_adapter_retries_transient_failure_once_then_returns_unavailable() -> None:
    attempts = 0

    def handler(_: httpx2.Request) -> httpx2.Response:
        nonlocal attempts
        attempts += 1
        return httpx2.Response(503, json=load_json("trendradar_unavailable.json"))

    client = httpx2.Client(transport=httpx2.MockTransport(handler))
    adapter = TrendRadarAdapter(
        client=client,
        endpoint="https://trendradar.test/mcp/latest",
        clock=lambda: FIXED_NOW,
    )

    result = adapter.fetch_latest("global")

    assert attempts == 2
    assert result.candidates == []
    assert result.warnings == ["sidecar_unavailable:http_503"]


def test_trendradar_adapter_retries_transport_timeout_once_then_returns_unavailable() -> None:
    attempts = 0

    def handler(_: httpx2.Request) -> httpx2.Response:
        nonlocal attempts
        attempts += 1
        raise httpx2.TransportError("timeout")

    client = httpx2.Client(transport=httpx2.MockTransport(handler))
    adapter = TrendRadarAdapter(
        client=client,
        endpoint="https://trendradar.test/mcp/latest",
        clock=lambda: FIXED_NOW,
    )

    result = adapter.fetch_latest("global")

    assert attempts == 2
    assert result.candidates == []
    assert result.warnings == ["sidecar_unavailable:transport_error"]


def test_trendradar_health_and_read_only_fallback_selection(tmp_path: Path) -> None:
    export_path = tmp_path / "trendradar-export.json"
    export_bytes = json.dumps(load_json("trendradar_latest.json")).encode()
    export_path.write_bytes(export_bytes)

    def handler(request: httpx2.Request) -> httpx2.Response:
        assert request.url.path == "/health"
        return httpx2.Response(503, json=load_json("trendradar_unavailable.json"))

    client = httpx2.Client(transport=httpx2.MockTransport(handler))
    adapter = TrendRadarAdapter(
        client=client,
        endpoint="https://trendradar.test/mcp/latest",
        health_endpoint="https://trendradar.test/health",
        clock=lambda: FIXED_NOW,
    )
    fallback = ReadOnlyTrendImport(export_path, clock=lambda: FIXED_NOW)

    health = adapter.health()
    selected = select_trend_adapter(health, adapter, fallback)
    result = selected.fetch_latest("global")

    assert health == SidecarHealth(
        provider="trendradar",
        status="unavailable",
        checked_at=FIXED_NOW,
        version=None,
        error_code="http_503",
    )
    assert selected is fallback
    assert result.candidates
    assert export_path.read_bytes() == export_bytes
