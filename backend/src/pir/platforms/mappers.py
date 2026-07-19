from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

from pir.core.contracts import (
    AccountCandidate,
    ContentCandidate,
    ContentType,
    ProviderEnvelope,
    ProviderResult,
)
from pir.platforms.endpoints import TikHubEndpoint, endpoint_by_key
from pir.platforms.protocol import TikHubPageResult


def _mapping(value: object, field: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise ValueError(f"{field} must be an object")
    return value


def _items(value: object, field: str) -> list[object]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise ValueError(f"{field} must be a list")
    return value


def _text(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    stripped = value.strip()
    return stripped or None


def _required_text(value: object, field: str) -> str:
    parsed = _text(value)
    if parsed is None:
        raise ValueError(f"{field} is required")
    return parsed


def _integer(value: object) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _metrics(values: Mapping[str, Any], fields: Mapping[str, str]) -> dict[str, int]:
    metrics: dict[str, int] = {}
    for source_name, canonical_name in fields.items():
        value = _integer(values.get(source_name))
        if value is not None:
            metrics[canonical_name] = value
    return metrics


def _epoch(value: object, *, milliseconds: bool = False) -> datetime | None:
    timestamp = _integer(value)
    if timestamp is None:
        return None
    seconds = timestamp / 1000 if milliseconds else timestamp
    try:
        return datetime.fromtimestamp(seconds, tz=UTC)
    except (OverflowError, OSError, ValueError):
        return None


def _iso_datetime(value: object) -> datetime | None:
    text = _text(value)
    if text is None:
        return None
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return parsed.astimezone(UTC)


def _douyin(
    data: Mapping[str, Any],
) -> tuple[list[ContentCandidate], list[AccountCandidate], list[str]]:
    contents: list[ContentCandidate] = []
    accounts: list[AccountCandidate] = []
    warnings: list[str] = []
    for index, raw_item in enumerate(_items(data.get("aweme_list"), "data.aweme_list")):
        if not isinstance(raw_item, Mapping):
            warnings.append(f"douyin:content[{index}]:malformed_item")
            continue
        item = raw_item
        content_id = _text(item.get("aweme_id"))
        if content_id is None:
            warnings.append(f"douyin:content[{index}]:missing_required_id")
            continue
        author = item.get("author")
        author_data = author if isinstance(author, Mapping) else {}
        statistics = item.get("statistics")
        stats = statistics if isinstance(statistics, Mapping) else {}
        contents.append(
            ContentCandidate(
                platform_content_id=content_id,
                content_type=ContentType.VIDEO,
                title=_text(item.get("desc")),
                author_external_id=_text(author_data.get("sec_uid")),
                published_at=_epoch(item.get("create_time")),
                interaction_metrics=_metrics(
                    stats,
                    {
                        "digg_count": "likes",
                        "comment_count": "comments",
                        "share_count": "shares",
                    },
                ),
                source_url=_text(item.get("share_url")),
            )
        )
    for index, raw_account in enumerate(_items(data.get("user_list"), "data.user_list")):
        if not isinstance(raw_account, Mapping):
            warnings.append(f"douyin:account[{index}]:malformed_item")
            continue
        account = raw_account
        account_id = _text(account.get("sec_uid"))
        if account_id is None:
            warnings.append(f"douyin:account[{index}]:missing_required_id")
            continue
        accounts.append(
            AccountCandidate(
                platform_account_id=account_id,
                display_name=_text(account.get("nickname")),
                profile_url=_text(account.get("profile_url")),
            )
        )
    return contents, accounts, warnings


def _xiaohongshu(
    data: Mapping[str, Any],
) -> tuple[list[ContentCandidate], list[AccountCandidate], list[str]]:
    contents: list[ContentCandidate] = []
    accounts: list[AccountCandidate] = []
    warnings: list[str] = []
    for index, raw_item in enumerate(_items(data.get("items"), "data.items")):
        if not isinstance(raw_item, Mapping):
            warnings.append(f"xiaohongshu:content[{index}]:malformed_item")
            continue
        item = raw_item
        content_id = _text(item.get("id"))
        if content_id is None:
            warnings.append(f"xiaohongshu:content[{index}]:missing_required_id")
            continue
        note_value = item.get("note_card")
        note = note_value if isinstance(note_value, Mapping) else {}
        user_value = note.get("user")
        user = user_value if isinstance(user_value, Mapping) else {}
        interactions_value = note.get("interact_info")
        interactions = interactions_value if isinstance(interactions_value, Mapping) else {}
        source_type = _text(note.get("type"))
        content_type = ContentType.IMAGE if source_type == "image" else ContentType.VIDEO
        contents.append(
            ContentCandidate(
                platform_content_id=content_id,
                content_type=content_type,
                title=_text(note.get("display_title")),
                author_external_id=_text(user.get("user_id")),
                published_at=_epoch(note.get("time"), milliseconds=True),
                interaction_metrics=_metrics(
                    interactions,
                    {
                        "liked_count": "likes",
                        "comment_count": "comments",
                        "shared_count": "shares",
                    },
                ),
                source_url=_text(note.get("url")),
            )
        )
    for index, raw_account in enumerate(_items(data.get("users"), "data.users")):
        if not isinstance(raw_account, Mapping):
            warnings.append(f"xiaohongshu:account[{index}]:malformed_item")
            continue
        account = raw_account
        account_id = _text(account.get("user_id"))
        if account_id is None:
            warnings.append(f"xiaohongshu:account[{index}]:missing_required_id")
            continue
        accounts.append(
            AccountCandidate(
                platform_account_id=account_id,
                display_name=_text(account.get("nickname")),
                profile_url=_text(account.get("profile_url")),
            )
        )
    return contents, accounts, warnings


def _bilibili(
    data: Mapping[str, Any],
) -> tuple[list[ContentCandidate], list[AccountCandidate], list[str]]:
    contents: list[ContentCandidate] = []
    accounts: list[AccountCandidate] = []
    warnings: list[str] = []
    for index, raw_item in enumerate(_items(data.get("result"), "data.result")):
        if not isinstance(raw_item, Mapping):
            warnings.append(f"bilibili:content[{index}]:malformed_item")
            continue
        item = raw_item
        content_id = _text(item.get("bvid"))
        if content_id is None:
            warnings.append(f"bilibili:content[{index}]:missing_required_id")
            continue
        author_value = item.get("author")
        author = author_value if isinstance(author_value, Mapping) else {}
        stats_value = item.get("stat")
        stats = stats_value if isinstance(stats_value, Mapping) else {}
        contents.append(
            ContentCandidate(
                platform_content_id=content_id,
                content_type=ContentType.VIDEO,
                title=_text(item.get("title")),
                author_external_id=_text(author.get("mid")),
                published_at=_epoch(item.get("pubdate")),
                interaction_metrics=_metrics(
                    stats,
                    {"view": "views", "like": "likes", "reply": "comments"},
                ),
                source_url=_text(item.get("arcurl")),
            )
        )
    for index, raw_account in enumerate(_items(data.get("users"), "data.users")):
        if not isinstance(raw_account, Mapping):
            warnings.append(f"bilibili:account[{index}]:malformed_item")
            continue
        account = raw_account
        account_id = _text(account.get("mid"))
        if account_id is None:
            warnings.append(f"bilibili:account[{index}]:missing_required_id")
            continue
        accounts.append(
            AccountCandidate(
                platform_account_id=account_id,
                display_name=_text(account.get("name")),
                profile_url=_text(account.get("profile_url")),
            )
        )
    return contents, accounts, warnings


def _youtube(
    data: Mapping[str, Any],
) -> tuple[list[ContentCandidate], list[AccountCandidate], list[str]]:
    contents: list[ContentCandidate] = []
    accounts: list[AccountCandidate] = []
    warnings: list[str] = []
    for index, raw_item in enumerate(_items(data.get("items"), "data.items")):
        if not isinstance(raw_item, Mapping):
            warnings.append(f"youtube:content[{index}]:malformed_item")
            continue
        item = raw_item
        content_id = _text(item.get("video_id"))
        if content_id is None:
            warnings.append(f"youtube:content[{index}]:missing_required_id")
            continue
        channel_value = item.get("channel")
        channel = channel_value if isinstance(channel_value, Mapping) else {}
        stats_value = item.get("statistics")
        stats = stats_value if isinstance(stats_value, Mapping) else {}
        contents.append(
            ContentCandidate(
                platform_content_id=content_id,
                content_type=ContentType.VIDEO,
                title=_text(item.get("title")),
                author_external_id=_text(channel.get("channel_id")),
                published_at=_iso_datetime(item.get("published_at")),
                interaction_metrics=_metrics(
                    stats,
                    {
                        "view_count": "views",
                        "like_count": "likes",
                        "comment_count": "comments",
                    },
                ),
                source_url=_text(item.get("url")),
            )
        )
    for index, raw_account in enumerate(_items(data.get("channels"), "data.channels")):
        if not isinstance(raw_account, Mapping):
            warnings.append(f"youtube:account[{index}]:malformed_item")
            continue
        account = raw_account
        account_id = _text(account.get("channel_id"))
        if account_id is None:
            warnings.append(f"youtube:account[{index}]:missing_required_id")
            continue
        accounts.append(
            AccountCandidate(
                platform_account_id=account_id,
                display_name=_text(account.get("title")),
                profile_url=_text(account.get("profile_url")),
            )
        )
    return contents, accounts, warnings


_MAPPERS = {
    "douyin": _douyin,
    "xiaohongshu": _xiaohongshu,
    "bilibili": _bilibili,
    "youtube": _youtube,
}


def map_tikhub_page(
    endpoint: TikHubEndpoint,
    payload: dict[str, Any],
    collected_at: datetime,
) -> TikHubPageResult:
    registered = endpoint_by_key(endpoint.key)
    if registered != endpoint or endpoint.deprecated:
        raise ValueError("endpoint does not match the pinned TikHub manifest")
    request_id = _required_text(payload.get("request_id"), "request_id")
    data = _mapping(payload.get("data"), "data")
    candidates: list[ContentCandidate | AccountCandidate] = []
    warnings: list[str] = []
    if endpoint.capability != "comments":
        try:
            mapper = _MAPPERS[endpoint.platform]
        except KeyError as exc:
            raise ValueError(f"unsupported TikHub platform: {endpoint.platform}") from exc
        contents, accounts, warnings = mapper(data)
        candidates.extend(contents)
        candidates.extend(accounts)

    cursor = _text(data.get("cursor"))
    has_more = data.get("has_more") is True
    if has_more and cursor is None:
        warnings.append(f"{endpoint.platform}:pagination:missing_cursor")
    return TikHubPageResult(
        result=ProviderResult(
            envelope=ProviderEnvelope(
                provider="tikhub",
                platform=endpoint.platform,
                capability=endpoint.capability,
                schema_version="tikhub-phase0-v1",
                request_id=request_id,
                collected_at=collected_at,
                raw_payload_reference=f"tikhub://request/{request_id}",
            ),
            candidates=candidates,
            warnings=warnings,
        ),
        raw_payload=payload,
        next_cursor=cursor,
        has_more=has_more,
    )
