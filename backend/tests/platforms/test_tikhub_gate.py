import json
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any, cast

import httpx2
import pytest
from pydantic import ValidationError
from sqlalchemy import select

from pir.core.contracts import CostAmount
from pir.db import Base, build_engine, build_session_factory
from pir.db.models import CostLedgerModel, ToolCallModel, WorkspaceModel
from pir.governance.models import BudgetPolicyModel, CostReservationModel
from pir.governance.schemas import ProviderSelection
from pir.operations.circuit import CircuitBreakerRegistry
from pir.operations.limits import TokenBucketRateLimiter
from pir.operations.runner import GovernedJobRunner, GovernedProviderCall
from pir.platforms.endpoints import TIKHUB_ENDPOINTS, endpoint_by_key, endpoint_by_path
from pir.platforms.protocol import LiveCallPermit
from pir.platforms.tikhub import TikHubAdapter, TikHubHttpTransport, TikHubRequestError

FIXED_NOW = datetime(2026, 7, 20, 12, 0, tzinfo=UTC)
SEARCH_ENDPOINT_KEY = "fetch_general_search_v2_api_v1_douyin_search_fetch_general_search_v2_post"

EXPECTED_ENDPOINTS = {
    (
        "fetch_general_search_v2_api_v1_douyin_search_fetch_general_search_v2_post",
        "POST",
        "/api/v1/douyin/search/fetch_general_search_v2",
    ),
    (
        "fetch_one_video_api_v1_douyin_web_fetch_one_video_v2_get",
        "GET",
        "/api/v1/douyin/web/fetch_one_video_v2",
    ),
    (
        "fetch_user_post_videos_api_v1_douyin_web_fetch_user_post_videos_get",
        "GET",
        "/api/v1/douyin/web/fetch_user_post_videos",
    ),
    (
        "fetch_query_user_api_v1_douyin_web_fetch_query_user_post",
        "POST",
        "/api/v1/douyin/web/fetch_query_user",
    ),
    (
        "fetch_search_notes_api_v1_xiaohongshu_web_v3_fetch_search_notes_get",
        "GET",
        "/api/v1/xiaohongshu/web_v3/fetch_search_notes",
    ),
    (
        "fetch_note_detail_api_v1_xiaohongshu_web_v3_fetch_note_detail_get",
        "GET",
        "/api/v1/xiaohongshu/web_v3/fetch_note_detail",
    ),
    (
        "fetch_note_comments_api_v1_xiaohongshu_web_v3_fetch_note_comments_get",
        "GET",
        "/api/v1/xiaohongshu/web_v3/fetch_note_comments",
    ),
    (
        "fetch_user_info_api_v1_xiaohongshu_web_v3_fetch_user_info_get",
        "GET",
        "/api/v1/xiaohongshu/web_v3/fetch_user_info",
    ),
    (
        "fetch_user_notes_api_v1_xiaohongshu_web_v3_fetch_user_notes_get",
        "GET",
        "/api/v1/xiaohongshu/web_v3/fetch_user_notes",
    ),
    (
        "fetch_general_search_api_v1_bilibili_web_fetch_general_search_get",
        "GET",
        "/api/v1/bilibili/web/fetch_general_search",
    ),
    (
        "fetch_one_video_v3_api_v1_bilibili_web_fetch_one_video_v3_get",
        "GET",
        "/api/v1/bilibili/web/fetch_one_video_v3",
    ),
    (
        "fetch_collect_folders_api_v1_bilibili_web_fetch_video_comments_get",
        "GET",
        "/api/v1/bilibili/web/fetch_video_comments",
    ),
    (
        "fetch_collect_folders_api_v1_bilibili_web_fetch_user_profile_get",
        "GET",
        "/api/v1/bilibili/web/fetch_user_profile",
    ),
    (
        "fetch_user_post_videos_api_v1_bilibili_web_fetch_user_post_videos_get",
        "GET",
        "/api/v1/bilibili/web/fetch_user_post_videos",
    ),
    (
        "get_general_search_v2_api_v1_youtube_web_v2_get_general_search_v2_get",
        "GET",
        "/api/v1/youtube/web_v2/get_general_search_v2",
    ),
    (
        "get_video_info_api_v1_youtube_web_v2_get_video_info_get",
        "GET",
        "/api/v1/youtube/web_v2/get_video_info",
    ),
    (
        "get_video_comments_api_v1_youtube_web_v2_get_video_comments_get",
        "GET",
        "/api/v1/youtube/web_v2/get_video_comments",
    ),
    (
        "get_channel_description_api_v1_youtube_web_v2_get_channel_description_get",
        "GET",
        "/api/v1/youtube/web_v2/get_channel_description",
    ),
    (
        "get_channel_videos_api_v1_youtube_web_v2_get_channel_videos_get",
        "GET",
        "/api/v1/youtube/web_v2/get_channel_videos",
    ),
    (
        "get_endpoint_info_api_v1_tikhub_user_get_endpoint_info_get",
        "GET",
        "/api/v1/tikhub/user/get_endpoint_info",
    ),
    (
        "calculate_price_api_v1_tikhub_user_calculate_price_get",
        "GET",
        "/api/v1/tikhub/user/calculate_price",
    ),
}


class RecordingRunner:
    def __init__(self) -> None:
        self.calls: list[GovernedProviderCall] = []

    def run(self, call: GovernedProviderCall) -> Any:
        self.calls.append(call)
        return call.invoke()


def _selection(
    *,
    platform: str = "douyin",
    capability: str = "search",
    amount: Decimal = Decimal("0.12500000"),
    unit: str = "credits",
    credentials_available: bool = True,
    tool_id: str | None = None,
) -> ProviderSelection:
    return ProviderSelection(
        provider="tikhub",
        tool_id=tool_id,
        platform=platform,
        capability=capability,
        health_status="healthy",
        estimated_cost_amount=amount,
        estimated_cost_unit=unit,
        requires_credentials=True,
        credentials_available=credentials_available,
    )


def _permit(
    *,
    endpoint_key: str = SEARCH_ENDPOINT_KEY,
    quoted_amount: Decimal = Decimal("0.12500000"),
    quoted_unit: str = "credits",
    cap_amount: Decimal = Decimal("0.25000000"),
    cap_unit: str = "credits",
    checked_at: datetime = FIXED_NOW,
    confirmation_id: str = "confirm-20260720-001",
) -> LiveCallPermit:
    return LiveCallPermit(
        endpoint_key=endpoint_key,
        api_key_present=True,
        quoted_cost=CostAmount(amount=quoted_amount, unit=quoted_unit),
        spend_cap=CostAmount(amount=cap_amount, unit=cap_unit),
        pricing_checked_at=checked_at,
        confirmation_id=confirmation_id,
    )


def _adapter(
    handler: Callable[[httpx2.Request], httpx2.Response],
    *,
    runner: RecordingRunner | GovernedJobRunner | None = None,
    api_key: str | None = "test-tikhub-key",
    max_response_bytes: int = 1024,
) -> tuple[TikHubAdapter, RecordingRunner | GovernedJobRunner]:
    selected_runner = runner or RecordingRunner()
    client = httpx2.Client(transport=httpx2.MockTransport(handler))
    transport = TikHubHttpTransport(
        client,
        api_key=api_key,
        base_url="https://mock.tikhub.local",
        max_response_bytes=max_response_bytes,
    )
    return (
        TikHubAdapter(
            transport,
            runner=cast(GovernedJobRunner, selected_runner),
            clock=lambda: FIXED_NOW,
        ),
        selected_runner,
    )


def _fetch(
    adapter: TikHubAdapter, *, selection: ProviderSelection | None = None, **kwargs: Any
) -> Any:
    return adapter.fetch_live(
        workspace_id=uuid.UUID("00000000-0000-0000-0000-000000000441"),
        selection=selection or _selection(),
        endpoint_key=kwargs.pop("endpoint_key", SEARCH_ENDPOINT_KEY),
        parameters={"keyword": "AI"},
        permit=kwargs.pop("permit", _permit()),
        budget_idempotency_key="tikhub:test:1",
        **kwargs,
    )


def test_endpoint_manifest_matches_pinned_inventory_exactly() -> None:
    actual = {(endpoint.key, endpoint.method, endpoint.path) for endpoint in TIKHUB_ENDPOINTS}

    assert actual == EXPECTED_ENDPOINTS
    assert len(TIKHUB_ENDPOINTS) == 21
    assert all(endpoint.deprecated is False for endpoint in TIKHUB_ENDPOINTS)
    assert endpoint_by_key(SEARCH_ENDPOINT_KEY).path.endswith("fetch_general_search_v2")
    assert endpoint_by_path("/api/v1/youtube/web_v2/get_video_info").platform == "youtube"


@pytest.mark.parametrize("lookup", ["unknown_operation", "/api/v1/douyin/deprecated"])
def test_endpoint_manifest_rejects_unregistered_keys_and_paths(lookup: str) -> None:
    with pytest.raises(LookupError, match="unregistered TikHub endpoint"):
        if lookup.startswith("/"):
            endpoint_by_path(lookup)
        else:
            endpoint_by_key(lookup)


def test_live_call_permit_rejects_float_amounts_and_missing_confirmation() -> None:
    with pytest.raises(ValidationError):
        LiveCallPermit.model_validate(
            {
                "endpoint_key": SEARCH_ENDPOINT_KEY,
                "api_key_present": True,
                "quoted_cost": {"amount": 0.1, "unit": "credits"},
                "spend_cap": {"amount": Decimal("1"), "unit": "credits"},
                "pricing_checked_at": FIXED_NOW,
                "confirmation_id": "confirmed",
            }
        )
    with pytest.raises(ValidationError):
        _permit(confirmation_id="")
    with pytest.raises(ValidationError, match="eight decimal places"):
        _permit(quoted_amount=Decimal("0.000000001"))


def test_pricing_fixture_preserves_decimal_quote_and_confirmation_evidence() -> None:
    fixture = json.loads(
        Path("backend/tests/fixtures/tikhub/pricing.json").read_text(encoding="utf-8")
    )

    permit = _permit(
        endpoint_key=fixture["endpoint_key"],
        quoted_amount=Decimal(fixture["quoted_cost"]["amount"]),
        quoted_unit=fixture["quoted_cost"]["unit"],
        cap_amount=Decimal(fixture["spend_cap"]["amount"]),
        cap_unit=fixture["spend_cap"]["unit"],
        checked_at=datetime.fromisoformat(fixture["pricing_checked_at"].replace("Z", "+00:00")),
        confirmation_id=fixture["confirmation_id"],
    )

    assert permit.quoted_cost.amount == Decimal("0.12500000")
    assert permit.spend_cap.amount == Decimal("0.25000000")
    assert permit.pricing_checked_at == FIXED_NOW


@pytest.mark.parametrize(
    ("selection", "permit", "api_key", "endpoint_key", "message"),
    [
        (_selection(), _permit(), None, SEARCH_ENDPOINT_KEY, "credentials"),
        (
            _selection(credentials_available=False),
            _permit(),
            "test-key",
            SEARCH_ENDPOINT_KEY,
            "credentials",
        ),
        (
            _selection(),
            _permit(checked_at=FIXED_NOW - timedelta(minutes=15, seconds=1)),
            "test-key",
            SEARCH_ENDPOINT_KEY,
            "quote",
        ),
        (
            _selection(),
            _permit(checked_at=FIXED_NOW + timedelta(seconds=1)),
            "test-key",
            SEARCH_ENDPOINT_KEY,
            "quote",
        ),
        (
            _selection(),
            _permit(quoted_unit="credits", cap_unit="usd"),
            "test-key",
            SEARCH_ENDPOINT_KEY,
            "unit",
        ),
        (
            _selection(),
            _permit(quoted_amount=Decimal("0.3"), cap_amount=Decimal("0.2")),
            "test-key",
            SEARCH_ENDPOINT_KEY,
            "cap",
        ),
        (
            _selection(amount=Decimal("0.2")),
            _permit(),
            "test-key",
            SEARCH_ENDPOINT_KEY,
            "selection",
        ),
        (
            _selection(unit="usd"),
            _permit(),
            "test-key",
            SEARCH_ENDPOINT_KEY,
            "selection",
        ),
        (
            _selection(platform="youtube"),
            _permit(),
            "test-key",
            SEARCH_ENDPOINT_KEY,
            "selection",
        ),
        (
            _selection(tool_id="dynamic-tikhub-tool"),
            _permit(),
            "test-key",
            SEARCH_ENDPOINT_KEY,
            "selection",
        ),
        (
            _selection(),
            _permit(endpoint_key="different-operation"),
            "test-key",
            SEARCH_ENDPOINT_KEY,
            "endpoint",
        ),
        (
            _selection(),
            _permit(),
            "test-key",
            "unknown-operation",
            "endpoint",
        ),
    ],
)
def test_rejected_permits_never_reach_runner_or_transport(
    selection: ProviderSelection,
    permit: LiveCallPermit,
    api_key: str | None,
    endpoint_key: str,
    message: str,
) -> None:
    requests: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        requests.append(request)
        return httpx2.Response(200, json={"request_id": "must-not-run"})

    adapter, runner = _adapter(handler, api_key=api_key)

    with pytest.raises(ValueError, match=message):
        _fetch(adapter, selection=selection, permit=permit, endpoint_key=endpoint_key)

    assert isinstance(runner, RecordingRunner)
    assert runner.calls == []
    assert requests == []


def test_valid_call_uses_durable_budget_rate_circuit_and_mock_transport(tmp_path: Path) -> None:
    engine = build_engine(f"sqlite:///{tmp_path / 'tikhub-gate.db'}")
    Base.metadata.create_all(engine)
    session_factory = build_session_factory(engine)
    workspace_id = uuid.UUID("00000000-0000-0000-0000-000000000441")
    with session_factory() as session:
        session.add(WorkspaceModel(id=workspace_id, name="tikhub"))
        session.flush()
        session.add(
            BudgetPolicyModel(
                workspace_id=workspace_id,
                period="request",
                limit_amount=Decimal("0.25000000"),
                unit="credits",
            )
        )
        session.commit()

    requests: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        requests.append(request)
        assert request.method == "POST"
        assert request.url.path == "/api/v1/douyin/search/fetch_general_search_v2"
        assert request.headers["authorization"] == "Bearer test-tikhub-key"
        return httpx2.Response(200, json={"request_id": "mock-request-1", "data": {"items": []}})

    runner = GovernedJobRunner(
        session_factory,
        rate_limiter=TokenBucketRateLimiter(capacity=1, refill_rate=1.0),
        circuits=CircuitBreakerRegistry(failure_threshold=2, open_duration_seconds=30),
    )
    adapter, _ = _adapter(handler, runner=runner)

    page = _fetch(adapter)

    assert len(requests) == 1
    assert page.result.envelope.request_id == "mock-request-1"
    assert page.result.envelope.actual_cost == CostAmount(
        amount=Decimal("0.12500000"), unit="credits"
    )
    assert page.raw_payload == {"request_id": "mock-request-1", "data": {"items": []}}
    assert "raw_payload" not in page.model_dump(mode="json")
    assert adapter.health().status == "healthy"
    with session_factory() as session:
        tool_call = session.scalar(select(ToolCallModel))
        reservation = session.scalar(select(CostReservationModel))
        ledger = session.scalar(select(CostLedgerModel))
    assert tool_call is not None
    assert tool_call.status == "succeeded"
    assert tool_call.parameters_summary == {
        "endpoint_key": SEARCH_ENDPOINT_KEY,
        "parameter_keys": ["keyword"],
        "confirmation_id": "confirm-20260720-001",
        "pricing_checked_at": "2026-07-20T12:00:00+00:00",
        "quoted_cost": {"amount": "0.12500000", "unit": "credits"},
        "spend_cap": {"amount": "0.25000000", "unit": "credits"},
    }
    assert "test-tikhub-key" not in str(tool_call.parameters_summary)
    assert reservation is not None
    assert reservation.status == "settled"
    assert ledger is not None
    assert ledger.amount == Decimal("0.12500000")


@pytest.mark.parametrize(
    ("status_code", "payload", "expected_status", "expected_error"),
    [
        (401, {"detail": "bad key"}, "unavailable", "authentication_error"),
        (403, {"detail": "forbidden"}, "unavailable", "permission_error"),
        (429, {"detail": "slow down"}, "degraded", "rate_limited"),
        (503, {"detail": "down"}, "degraded", "provider_unavailable"),
        (200, ["not", "an", "object"], "degraded", "schema_mismatch"),
    ],
)
def test_http_and_schema_errors_update_health_without_leaking_secret(
    status_code: int,
    payload: object,
    expected_status: str,
    expected_error: str,
) -> None:
    requests: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        requests.append(request)
        return httpx2.Response(status_code, json=payload, headers={"Retry-After": "7"})

    adapter, _ = _adapter(handler, api_key="super-secret-key")

    with pytest.raises(TikHubRequestError) as caught:
        _fetch(adapter)

    assert caught.value.error_code == expected_error
    assert len(requests) == 1
    assert adapter.health().status == expected_status
    assert adapter.health().error_code == expected_error
    assert "super-secret-key" not in str(caught.value)
    assert "super-secret-key" not in adapter.health().model_dump_json()


def test_transport_enforces_bounded_timeout_and_response_size() -> None:
    client = httpx2.Client(
        transport=httpx2.MockTransport(
            lambda _: httpx2.Response(200, json={"request_id": "r", "data": "x" * 200})
        )
    )
    with pytest.raises(ValueError, match="timeout"):
        TikHubHttpTransport(client, api_key="key", timeout_seconds=31)

    transport = TikHubHttpTransport(
        client,
        api_key="key",
        base_url="https://mock.tikhub.local",
        max_response_bytes=32,
    )
    adapter = TikHubAdapter(
        transport,
        runner=cast(GovernedJobRunner, RecordingRunner()),
        clock=lambda: FIXED_NOW,
    )
    with pytest.raises(TikHubRequestError) as caught:
        _fetch(adapter)
    assert caught.value.error_code == "response_too_large"
    assert adapter.health().status == "degraded"
