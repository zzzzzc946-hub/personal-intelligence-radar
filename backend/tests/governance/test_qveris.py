from datetime import UTC, datetime
from decimal import Decimal

import httpx2
import pytest

FIXED_NOW = datetime(2026, 7, 20, 8, 0, tzinfo=UTC)


def _adapter_type() -> type[object]:
    from pir.governance.qveris import QVerisAdapter

    return QVerisAdapter


def test_qveris_maps_discover_inspect_call_usage_and_credits() -> None:
    requests: list[tuple[str, str]] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        requests.append((request.method, request.url.path))
        assert request.headers["authorization"] == "Bearer test-key"
        if request.url.path == "/api/v1/search":
            return httpx2.Response(
                200,
                json={
                    "tools": [
                        {
                            "id": "web-search",
                            "platform": "public-web",
                            "capability": "search",
                            "estimated_cost": {"amount": "1.00000000", "unit": "credits"},
                        }
                    ]
                },
            )
        if request.url.path == "/api/v1/tools/by-ids":
            return httpx2.Response(
                200,
                json={
                    "tools": [
                        {
                            "id": "web-search",
                            "platform": "public-web",
                            "capability": "search",
                            "estimated_cost": {"amount": "0.75000000", "unit": "credits"},
                        }
                    ]
                },
            )
        if request.url.path == "/api/v1/tools/execute":
            return httpx2.Response(
                200,
                json={
                    "request_id": "qveris-request-1",
                    "platform": "public-web",
                    "capability": "search",
                    "raw_payload_reference": "qveris://qveris-request-1",
                    "estimated_cost": {"amount": "1.00000000", "unit": "credits"},
                    "actual_cost": {"amount": "0.62500000", "unit": "credits"},
                },
            )
        if request.url.path == "/api/v1/auth/usage/history/v2/summary":
            return httpx2.Response(
                200,
                json={"credits_spent": "3.50000000", "unit": "credits"},
            )
        if request.url.path == "/api/v1/auth/credits":
            return httpx2.Response(
                200,
                json={"credits": "10.00000000", "unit": "credits"},
            )
        raise AssertionError(f"unexpected QVeris path: {request.url.path}")

    client = httpx2.Client(transport=httpx2.MockTransport(handler))
    adapter = _adapter_type()(client, api_key="test-key", clock=lambda: FIXED_NOW)

    discovered = adapter.discover("public web search")
    inspected = adapter.inspect(["web-search"])
    result = adapter.call("web-search", {"query": "AI"})
    usage = adapter.usage()

    assert discovered[0].tool_id == "web-search"
    assert discovered[0].estimated_cost_amount == Decimal("1.00000000")
    assert inspected[0].estimated_cost_amount == Decimal("0.75000000")
    assert result.envelope.provider == "qveris"
    assert result.envelope.request_id == "qveris-request-1"
    assert result.envelope.actual_cost is not None
    assert result.envelope.actual_cost.amount == Decimal("0.62500000")
    assert result.candidates == []
    assert usage.credits_spent == Decimal("3.50000000")
    assert usage.credits_remaining == Decimal("10.00000000")
    assert usage.unit == "credits"
    assert adapter.health().status == "healthy"
    assert requests == [
        ("POST", "/api/v1/search"),
        ("POST", "/api/v1/tools/by-ids"),
        ("POST", "/api/v1/tools/execute"),
        ("GET", "/api/v1/auth/usage/history/v2/summary"),
        ("GET", "/api/v1/auth/credits"),
    ]


def test_qveris_without_credentials_sends_no_request() -> None:
    request_count = 0

    def handler(_: httpx2.Request) -> httpx2.Response:
        nonlocal request_count
        request_count += 1
        raise AssertionError("missing credentials must prevent every request")

    client = httpx2.Client(transport=httpx2.MockTransport(handler))
    adapter = _adapter_type()(client, api_key=None, clock=lambda: FIXED_NOW)

    assert adapter.discover("search") == []
    assert adapter.inspect(["web-search"]) == []
    result = adapter.call("web-search", {"query": "AI"})
    usage = adapter.usage()

    assert request_count == 0
    assert result.candidates == []
    assert "qveris_unavailable:missing_credentials" in result.warnings
    assert usage.warnings == ["qveris_unavailable:missing_credentials"]
    assert adapter.health().status == "unavailable"
    assert adapter.health().error_code == "missing_credentials"


@pytest.mark.parametrize(
    ("status_code", "expected_status", "expected_error"),
    [
        (401, "unavailable", "invalid_credentials"),
        (429, "degraded", "quota_exhausted"),
    ],
)
def test_qveris_http_failures_degrade_without_raising(
    status_code: int,
    expected_status: str,
    expected_error: str,
) -> None:
    def handler(_: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(status_code, json={"detail": "redacted"})

    client = httpx2.Client(transport=httpx2.MockTransport(handler))
    adapter = _adapter_type()(client, api_key="test-key", clock=lambda: FIXED_NOW)

    assert adapter.discover("search") == []
    assert adapter.health().status == expected_status
    assert adapter.health().error_code == expected_error


def test_qveris_timeout_degrades_without_raising() -> None:
    def handler(_: httpx2.Request) -> httpx2.Response:
        raise httpx2.TransportError("timeout with secret test-key")

    client = httpx2.Client(transport=httpx2.MockTransport(handler))
    adapter = _adapter_type()(client, api_key="test-key", clock=lambda: FIXED_NOW)

    assert adapter.inspect(["web-search"]) == []
    assert adapter.health().status == "degraded"
    assert adapter.health().error_code == "transport_error"
    assert "test-key" not in (adapter.health().message or "")


def test_qveris_malformed_and_float_cost_responses_degrade() -> None:
    responses = iter(
        [
            httpx2.Response(200, json={"tools": "not-a-list"}),
            httpx2.Response(
                200,
                json={
                    "tools": [
                        {
                            "id": "unsafe-float",
                            "platform": "public-web",
                            "capability": "search",
                            "estimated_cost": {"amount": 0.25, "unit": "credits"},
                        }
                    ]
                },
            ),
        ]
    )

    def handler(_: httpx2.Request) -> httpx2.Response:
        return next(responses)

    client = httpx2.Client(transport=httpx2.MockTransport(handler))
    adapter = _adapter_type()(client, api_key="test-key", clock=lambda: FIXED_NOW)

    assert adapter.discover("malformed") == []
    assert adapter.health().error_code == "schema_mismatch"
    assert adapter.discover("float") == []
    assert adapter.health().error_code == "schema_mismatch"


def test_qveris_malformed_call_contract_degrades_without_raising() -> None:
    def handler(_: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(
            200,
            json={
                "request_id": "request-1",
                "platform": "x" * 65,
                "capability": "search",
                "raw_payload_reference": "qveris://request-1",
                "estimated_cost": {"amount": "1.00000000", "unit": "credits"},
                "actual_cost": {"amount": "1.00000000", "unit": "credits"},
            },
        )

    client = httpx2.Client(transport=httpx2.MockTransport(handler))
    adapter = _adapter_type()(client, api_key="test-key", clock=lambda: FIXED_NOW)

    result = adapter.call("web-search", {"query": "AI"})

    assert result.candidates == []
    assert result.warnings == ["qveris_degraded:schema_mismatch"]
    assert adapter.health().status == "degraded"
    assert adapter.health().error_code == "schema_mismatch"


def test_qveris_usage_preserves_spend_when_credits_request_degrades() -> None:
    responses = iter(
        [
            httpx2.Response(
                200,
                json={"credits_spent": "3.50000000", "unit": "credits"},
            ),
            httpx2.Response(503, json={"detail": "unavailable"}),
        ]
    )

    def handler(_: httpx2.Request) -> httpx2.Response:
        return next(responses)

    client = httpx2.Client(transport=httpx2.MockTransport(handler))
    adapter = _adapter_type()(client, api_key="test-key", clock=lambda: FIXED_NOW)

    usage = adapter.usage()

    assert usage.credits_spent == Decimal("3.50000000")
    assert usage.credits_remaining is None
    assert usage.unit == "credits"
    assert usage.warnings == ["qveris_degraded:http_error"]


def test_qveris_usage_preserves_spend_when_credits_schema_is_invalid() -> None:
    responses = iter(
        [
            httpx2.Response(
                200,
                json={"credits_spent": "3.50000000", "unit": "credits"},
            ),
            httpx2.Response(200, json={"credits": 10.0, "unit": "credits"}),
        ]
    )

    def handler(_: httpx2.Request) -> httpx2.Response:
        return next(responses)

    client = httpx2.Client(transport=httpx2.MockTransport(handler))
    adapter = _adapter_type()(client, api_key="test-key", clock=lambda: FIXED_NOW)

    usage = adapter.usage()

    assert usage.credits_spent == Decimal("3.50000000")
    assert usage.credits_remaining is None
    assert usage.unit == "credits"
    assert usage.warnings == ["qveris_degraded:schema_mismatch"]


@pytest.mark.parametrize("timeout_seconds", [-1.0, 0.0, 31.0, float("inf")])
def test_qveris_rejects_unbounded_timeout(timeout_seconds: float) -> None:
    client = httpx2.Client(transport=httpx2.MockTransport(lambda _: httpx2.Response(200, json={})))

    with pytest.raises(ValueError):
        _adapter_type()(
            client,
            api_key="test-key",
            clock=lambda: FIXED_NOW,
            timeout_seconds=timeout_seconds,
        )
