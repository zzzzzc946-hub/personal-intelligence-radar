import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from pir.core.contracts import AccountCandidate, ContentCandidate, ContentType
from pir.platforms.endpoints import endpoint_by_key
from pir.platforms.mappers import map_tikhub_page

FIXTURE_DIR = Path("backend/tests/fixtures/tikhub")
COLLECTED_AT = datetime(2026, 7, 20, 12, 30, tzinfo=UTC)


@pytest.mark.parametrize(
    (
        "fixture_name",
        "endpoint_key",
        "platform",
        "content_id",
        "account_id",
        "content_type",
        "published_at",
        "metric_name",
        "metric_value",
    ),
    [
        (
            "douyin_page.json",
            "fetch_general_search_v2_api_v1_douyin_search_fetch_general_search_v2_post",
            "douyin",
            "douyin-video-1",
            "douyin-user-1",
            ContentType.VIDEO,
            datetime(2023, 11, 14, 22, 13, 20, tzinfo=UTC),
            "likes",
            120,
        ),
        (
            "xiaohongshu_page.json",
            "fetch_search_notes_api_v1_xiaohongshu_web_v3_fetch_search_notes_get",
            "xiaohongshu",
            "xiaohongshu-note-1",
            "xiaohongshu-user-1",
            ContentType.IMAGE,
            datetime(2023, 11, 14, 22, 13, 20, tzinfo=UTC),
            "likes",
            42,
        ),
        (
            "bilibili_page.json",
            "fetch_general_search_api_v1_bilibili_web_fetch_general_search_get",
            "bilibili",
            "BV1platform001",
            "bilibili-user-1",
            ContentType.VIDEO,
            datetime(2023, 11, 14, 22, 15, tzinfo=UTC),
            "views",
            900,
        ),
        (
            "youtube_page.json",
            "get_general_search_v2_api_v1_youtube_web_v2_get_general_search_v2_get",
            "youtube",
            "youtube-video-1",
            "youtube-channel-1",
            ContentType.VIDEO,
            datetime(2026, 7, 20, 1, 2, 3, tzinfo=UTC),
            "views",
            1500,
        ),
    ],
)
def test_maps_content_and_account_candidates_from_four_platform_fixtures(
    fixture_name: str,
    endpoint_key: str,
    platform: str,
    content_id: str,
    account_id: str,
    content_type: ContentType,
    published_at: datetime,
    metric_name: str,
    metric_value: int,
) -> None:
    payload = json.loads((FIXTURE_DIR / fixture_name).read_text(encoding="utf-8"))
    endpoint = endpoint_by_key(endpoint_key)

    page = map_tikhub_page(endpoint, payload, COLLECTED_AT)

    assert page.result.envelope.provider == "tikhub"
    assert page.result.envelope.platform == platform
    assert page.result.envelope.capability == "search"
    assert page.result.envelope.request_id == payload["request_id"]
    assert page.result.envelope.collected_at == COLLECTED_AT
    assert page.result.envelope.raw_payload_reference == (
        f"tikhub://request/{payload['request_id']}"
    )
    assert page.raw_payload == payload
    assert page.next_cursor == payload["data"]["cursor"]
    assert page.has_more is True
    assert len(page.result.warnings) == 1
    assert "missing_required_id" in page.result.warnings[0]

    content = next(
        candidate for candidate in page.result.candidates if isinstance(candidate, ContentCandidate)
    )
    account = next(
        candidate for candidate in page.result.candidates if isinstance(candidate, AccountCandidate)
    )
    assert content.platform_content_id == content_id
    assert content.content_type == content_type
    assert content.author_external_id == account_id
    assert content.published_at == published_at
    assert content.interaction_metrics[metric_name] == metric_value
    assert content.source_url is not None
    assert content.provider_fields == {}
    assert account.platform_account_id == account_id
    assert account.profile_url is not None
    assert account.provider_fields == {}
    serialized = page.result.model_dump(mode="json")
    assert "provider_fields" not in serialized["candidates"][0]
    assert "cursor" not in str(serialized)


def test_comments_remain_raw_evidence_without_candidates() -> None:
    endpoint = endpoint_by_key(
        "fetch_note_comments_api_v1_xiaohongshu_web_v3_fetch_note_comments_get"
    )
    payload = {
        "request_id": "comment-request-1",
        "data": {
            "comments": [{"id": "comment-1", "body": "private comment body"}],
            "cursor": "private-comment-cursor",
            "has_more": False,
        },
    }

    page = map_tikhub_page(endpoint, payload, COLLECTED_AT)

    assert page.result.candidates == []
    assert page.raw_payload == payload
    serialized = page.model_dump(mode="json")
    assert "private comment body" not in str(serialized)
    assert "private-comment-cursor" not in str(serialized)


def test_mapper_never_fabricates_missing_optional_values() -> None:
    endpoint = endpoint_by_key(
        "fetch_general_search_v2_api_v1_douyin_search_fetch_general_search_v2_post"
    )
    payload = {
        "request_id": "minimal-request",
        "data": {"aweme_list": [{"aweme_id": "minimal-video"}], "has_more": False},
    }

    page = map_tikhub_page(endpoint, payload, COLLECTED_AT)

    content = page.result.candidates[0]
    assert isinstance(content, ContentCandidate)
    assert content.title is None
    assert content.author_external_id is None
    assert content.published_at is None
    assert content.source_url is None
    assert content.interaction_metrics == {}
    assert page.next_cursor is None


def test_non_object_sibling_warns_without_losing_valid_candidates() -> None:
    endpoint = endpoint_by_key(
        "fetch_general_search_v2_api_v1_douyin_search_fetch_general_search_v2_post"
    )
    payload = {
        "request_id": "sibling-request",
        "data": {
            "aweme_list": [
                None,
                {"aweme_id": "valid-after-malformed"},
            ],
            "has_more": False,
        },
    }

    page = map_tikhub_page(endpoint, payload, COLLECTED_AT)

    assert len(page.result.candidates) == 1
    assert page.result.warnings == ["douyin:content[0]:malformed_item"]


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"request_id": "request-without-data"},
        {"request_id": "request", "data": []},
    ],
)
def test_mapper_rejects_malformed_page_contract(payload: dict[str, object]) -> None:
    endpoint = endpoint_by_key(
        "fetch_general_search_v2_api_v1_douyin_search_fetch_general_search_v2_post"
    )

    with pytest.raises(ValueError):
        map_tikhub_page(endpoint, payload, COLLECTED_AT)
