from collections.abc import Callable
from typing import Any

from pir.core.contracts import Candidate, ProviderResult
from pir.platforms.protocol import TikHubPageResult

CheckpointWriter = Callable[[str, dict[str, Any]], None]
PageFetcher = Callable[[str | None], TikHubPageResult]


def _compatible(first: ProviderResult, page: ProviderResult) -> bool:
    return (
        first.envelope.provider == page.envelope.provider
        and first.envelope.platform == page.envelope.platform
        and first.envelope.capability == page.envelope.capability
        and first.envelope.schema_version == page.envelope.schema_version
    )


def collect_pages(
    fetch_page: PageFetcher,
    *,
    max_pages: int,
    max_items: int,
    initial_cursor: str | None,
    save_checkpoint: CheckpointWriter,
) -> ProviderResult:
    if max_pages < 1:
        raise ValueError("max_pages must be positive")
    if max_items < 1:
        raise ValueError("max_items must be positive")

    cursor = initial_cursor
    seen_cursors = {initial_cursor} if initial_cursor is not None else set()
    first_result: ProviderResult | None = None
    candidates: list[Candidate] = []
    warnings: list[str] = []
    pages_completed = 0

    while pages_completed < max_pages:
        try:
            page = fetch_page(cursor)
        except (TypeError, ValueError):
            if first_result is None:
                raise
            warnings.append("pagination_partial:malformed_page")
            break
        if first_result is None:
            first_result = page.result
        elif not _compatible(first_result, page.result):
            warnings.append("pagination_partial:incompatible_page")
            break

        pages_completed += 1
        warnings.extend(page.result.warnings)
        remaining = max_items - len(candidates)
        page_candidates = list(page.result.candidates)
        candidates.extend(page_candidates[:remaining])

        if len(page_candidates) >= remaining:
            checkpoint = {
                "cursor": page.next_cursor,
                "pages_completed": pages_completed,
                "items_collected": len(candidates),
            }
            save_checkpoint("tikhub_pagination", checkpoint)
            warnings.append("pagination_stopped:max_items")
            break

        if not page.has_more:
            save_checkpoint(
                "tikhub_pagination",
                {
                    "cursor": None,
                    "pages_completed": pages_completed,
                    "items_collected": len(candidates),
                },
            )
            break
        if page.next_cursor is None:
            save_checkpoint(
                "tikhub_pagination",
                {
                    "cursor": None,
                    "pages_completed": pages_completed,
                    "items_collected": len(candidates),
                    "stop_reason": "missing_cursor",
                },
            )
            warnings.append("pagination_stopped:missing_cursor")
            break
        if page.next_cursor in seen_cursors:
            save_checkpoint(
                "tikhub_pagination",
                {
                    "cursor": None,
                    "pages_completed": pages_completed,
                    "items_collected": len(candidates),
                    "stop_reason": "repeated_cursor",
                },
            )
            warnings.append("pagination_stopped:repeated_cursor")
            break

        save_checkpoint(
            "tikhub_pagination",
            {
                "cursor": page.next_cursor,
                "pages_completed": pages_completed,
                "items_collected": len(candidates),
            },
        )
        if pages_completed >= max_pages:
            warnings.append("pagination_stopped:max_pages")
            break
        cursor = page.next_cursor
        seen_cursors.add(cursor)

    if first_result is None:
        raise RuntimeError("pagination completed without a ProviderResult")
    parameters_summary = dict(first_result.envelope.parameters_summary)
    parameters_summary["pagination"] = {
        "pages_completed": pages_completed,
        "items_collected": len(candidates),
        "partial": any(warning.startswith("pagination_") for warning in warnings),
    }
    envelope = first_result.envelope.model_copy(update={"parameters_summary": parameters_summary})
    return ProviderResult(
        envelope=envelope,
        candidates=candidates,
        warnings=warnings,
    )
