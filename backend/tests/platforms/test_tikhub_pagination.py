from datetime import UTC, datetime

import pytest

from pir.core.contracts import ContentCandidate, ContentType, ProviderEnvelope, ProviderResult
from pir.platforms.pagination import collect_pages
from pir.platforms.protocol import TikHubPageResult

COLLECTED_AT = datetime(2026, 7, 20, 13, 0, tzinfo=UTC)


def _page(
    page_number: int,
    *,
    item_count: int = 2,
    next_cursor: str | None = None,
    has_more: bool = False,
    platform: str = "douyin",
) -> TikHubPageResult:
    return TikHubPageResult(
        result=ProviderResult(
            envelope=ProviderEnvelope(
                provider="tikhub",
                platform=platform,
                capability="search",
                schema_version="tikhub-phase0-v1",
                request_id=f"request-{page_number}",
                collected_at=COLLECTED_AT,
                raw_payload_reference=f"tikhub://request/request-{page_number}",
            ),
            candidates=[
                ContentCandidate(
                    platform_content_id=f"video-{page_number}-{index}",
                    content_type=ContentType.VIDEO,
                )
                for index in range(item_count)
            ],
        ),
        raw_payload={"page": page_number, "cursor": next_cursor},
        next_cursor=next_cursor,
        has_more=has_more,
    )


def test_collects_pages_and_checkpoints_after_every_success() -> None:
    fetched: list[str | None] = []
    checkpoints: list[tuple[str, dict[str, object]]] = []
    pages = {
        None: _page(1, next_cursor="cursor-2", has_more=True),
        "cursor-2": _page(2),
    }

    result = collect_pages(
        lambda cursor: fetched.append(cursor) or pages[cursor],
        max_pages=3,
        max_items=10,
        initial_cursor=None,
        save_checkpoint=lambda key, value: checkpoints.append((key, value)),
    )

    assert fetched == [None, "cursor-2"]
    assert len(result.candidates) == 4
    assert result.warnings == []
    assert checkpoints == [
        (
            "tikhub_pagination",
            {"cursor": "cursor-2", "pages_completed": 1, "items_collected": 2},
        ),
        (
            "tikhub_pagination",
            {"cursor": None, "pages_completed": 2, "items_collected": 4},
        ),
    ]


def test_stops_at_max_pages_and_preserves_resume_cursor() -> None:
    checkpoints: list[dict[str, object]] = []

    result = collect_pages(
        lambda _: _page(1, next_cursor="cursor-2", has_more=True),
        max_pages=1,
        max_items=10,
        initial_cursor=None,
        save_checkpoint=lambda _, value: checkpoints.append(value),
    )

    assert len(result.candidates) == 2
    assert result.warnings == ["pagination_stopped:max_pages"]
    assert checkpoints[-1]["cursor"] == "cursor-2"


def test_stops_at_max_items_without_fetching_another_page() -> None:
    fetched: list[str | None] = []
    pages = {
        None: _page(1, next_cursor="cursor-2", has_more=True),
        "cursor-2": _page(2, next_cursor="cursor-3", has_more=True),
    }

    result = collect_pages(
        lambda cursor: fetched.append(cursor) or pages[cursor],
        max_pages=5,
        max_items=3,
        initial_cursor=None,
        save_checkpoint=lambda *_: None,
    )

    assert fetched == [None, "cursor-2"]
    assert [candidate.platform_content_id for candidate in result.candidates] == [
        "video-1-0",
        "video-1-1",
        "video-2-0",
    ]
    assert result.warnings == ["pagination_stopped:max_items"]


def test_repeated_cursor_stops_with_explicit_warning() -> None:
    checkpoints: list[dict[str, object]] = []

    result = collect_pages(
        lambda _: _page(1, next_cursor="loop", has_more=True),
        max_pages=5,
        max_items=10,
        initial_cursor="loop",
        save_checkpoint=lambda _, value: checkpoints.append(value),
    )

    assert len(result.candidates) == 2
    assert result.warnings == ["pagination_stopped:repeated_cursor"]
    assert checkpoints[-1]["cursor"] is None
    assert checkpoints[-1]["stop_reason"] == "repeated_cursor"


def test_malformed_later_page_returns_partial_results() -> None:
    fetched: list[str | None] = []

    def fetch(cursor: str | None) -> TikHubPageResult:
        fetched.append(cursor)
        if cursor == "cursor-2":
            raise ValueError("malformed page")
        return _page(1, next_cursor="cursor-2", has_more=True)

    result = collect_pages(
        fetch,
        max_pages=3,
        max_items=10,
        initial_cursor=None,
        save_checkpoint=lambda *_: None,
    )

    assert fetched == [None, "cursor-2"]
    assert len(result.candidates) == 2
    assert result.warnings == ["pagination_partial:malformed_page"]


def test_first_malformed_page_raises_without_fabricating_result() -> None:
    def fetch(_: str | None) -> TikHubPageResult:
        raise ValueError("malformed first page")

    with pytest.raises(ValueError, match="malformed first page"):
        collect_pages(
            fetch,
            max_pages=3,
            max_items=10,
            initial_cursor=None,
            save_checkpoint=lambda *_: None,
        )


def test_restart_uses_checkpoint_cursor() -> None:
    first_checkpoints: list[dict[str, object]] = []
    first = collect_pages(
        lambda _: _page(1, next_cursor="cursor-2", has_more=True),
        max_pages=1,
        max_items=10,
        initial_cursor=None,
        save_checkpoint=lambda _, value: first_checkpoints.append(value),
    )

    resume_cursor = first_checkpoints[-1]["cursor"]
    assert resume_cursor == "cursor-2"
    resumed = collect_pages(
        lambda cursor: _page(2) if cursor == resume_cursor else pytest.fail("wrong cursor"),
        max_pages=2,
        max_items=10,
        initial_cursor=str(resume_cursor),
        save_checkpoint=lambda *_: None,
    )

    assert len(first.candidates) == 2
    assert [candidate.platform_content_id for candidate in resumed.candidates] == [
        "video-2-0",
        "video-2-1",
    ]


@pytest.mark.parametrize(("max_pages", "max_items"), [(0, 1), (1, 0), (-1, 1), (1, -1)])
def test_rejects_non_positive_bounds_without_fetching(max_pages: int, max_items: int) -> None:
    calls: list[str | None] = []

    with pytest.raises(ValueError):
        collect_pages(
            lambda cursor: calls.append(cursor) or _page(1),
            max_pages=max_pages,
            max_items=max_items,
            initial_cursor=None,
            save_checkpoint=lambda *_: None,
        )

    assert calls == []
