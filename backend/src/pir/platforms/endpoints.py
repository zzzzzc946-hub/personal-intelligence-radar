from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class TikHubEndpoint:
    key: str
    method: str
    path: str
    platform: str
    capability: str
    deprecated: bool = False


TIKHUB_ENDPOINTS = (
    TikHubEndpoint(
        "fetch_general_search_v2_api_v1_douyin_search_fetch_general_search_v2_post",
        "POST",
        "/api/v1/douyin/search/fetch_general_search_v2",
        "douyin",
        "search",
    ),
    TikHubEndpoint(
        "fetch_one_video_api_v1_douyin_web_fetch_one_video_v2_get",
        "GET",
        "/api/v1/douyin/web/fetch_one_video_v2",
        "douyin",
        "content-detail",
    ),
    TikHubEndpoint(
        "fetch_user_post_videos_api_v1_douyin_web_fetch_user_post_videos_get",
        "GET",
        "/api/v1/douyin/web/fetch_user_post_videos",
        "douyin",
        "account-posts",
    ),
    TikHubEndpoint(
        "fetch_query_user_api_v1_douyin_web_fetch_query_user_post",
        "POST",
        "/api/v1/douyin/web/fetch_query_user",
        "douyin",
        "account-detail",
    ),
    TikHubEndpoint(
        "fetch_search_notes_api_v1_xiaohongshu_web_v3_fetch_search_notes_get",
        "GET",
        "/api/v1/xiaohongshu/web_v3/fetch_search_notes",
        "xiaohongshu",
        "search",
    ),
    TikHubEndpoint(
        "fetch_note_detail_api_v1_xiaohongshu_web_v3_fetch_note_detail_get",
        "GET",
        "/api/v1/xiaohongshu/web_v3/fetch_note_detail",
        "xiaohongshu",
        "content-detail",
    ),
    TikHubEndpoint(
        "fetch_note_comments_api_v1_xiaohongshu_web_v3_fetch_note_comments_get",
        "GET",
        "/api/v1/xiaohongshu/web_v3/fetch_note_comments",
        "xiaohongshu",
        "comments",
    ),
    TikHubEndpoint(
        "fetch_user_info_api_v1_xiaohongshu_web_v3_fetch_user_info_get",
        "GET",
        "/api/v1/xiaohongshu/web_v3/fetch_user_info",
        "xiaohongshu",
        "account-detail",
    ),
    TikHubEndpoint(
        "fetch_user_notes_api_v1_xiaohongshu_web_v3_fetch_user_notes_get",
        "GET",
        "/api/v1/xiaohongshu/web_v3/fetch_user_notes",
        "xiaohongshu",
        "account-posts",
    ),
    TikHubEndpoint(
        "fetch_general_search_api_v1_bilibili_web_fetch_general_search_get",
        "GET",
        "/api/v1/bilibili/web/fetch_general_search",
        "bilibili",
        "search",
    ),
    TikHubEndpoint(
        "fetch_one_video_v3_api_v1_bilibili_web_fetch_one_video_v3_get",
        "GET",
        "/api/v1/bilibili/web/fetch_one_video_v3",
        "bilibili",
        "content-detail",
    ),
    TikHubEndpoint(
        "fetch_collect_folders_api_v1_bilibili_web_fetch_video_comments_get",
        "GET",
        "/api/v1/bilibili/web/fetch_video_comments",
        "bilibili",
        "comments",
    ),
    TikHubEndpoint(
        "fetch_collect_folders_api_v1_bilibili_web_fetch_user_profile_get",
        "GET",
        "/api/v1/bilibili/web/fetch_user_profile",
        "bilibili",
        "account-detail",
    ),
    TikHubEndpoint(
        "fetch_user_post_videos_api_v1_bilibili_web_fetch_user_post_videos_get",
        "GET",
        "/api/v1/bilibili/web/fetch_user_post_videos",
        "bilibili",
        "account-posts",
    ),
    TikHubEndpoint(
        "get_general_search_v2_api_v1_youtube_web_v2_get_general_search_v2_get",
        "GET",
        "/api/v1/youtube/web_v2/get_general_search_v2",
        "youtube",
        "search",
    ),
    TikHubEndpoint(
        "get_video_info_api_v1_youtube_web_v2_get_video_info_get",
        "GET",
        "/api/v1/youtube/web_v2/get_video_info",
        "youtube",
        "content-detail",
    ),
    TikHubEndpoint(
        "get_video_comments_api_v1_youtube_web_v2_get_video_comments_get",
        "GET",
        "/api/v1/youtube/web_v2/get_video_comments",
        "youtube",
        "comments",
    ),
    TikHubEndpoint(
        "get_channel_description_api_v1_youtube_web_v2_get_channel_description_get",
        "GET",
        "/api/v1/youtube/web_v2/get_channel_description",
        "youtube",
        "account-detail",
    ),
    TikHubEndpoint(
        "get_channel_videos_api_v1_youtube_web_v2_get_channel_videos_get",
        "GET",
        "/api/v1/youtube/web_v2/get_channel_videos",
        "youtube",
        "account-posts",
    ),
    TikHubEndpoint(
        "get_endpoint_info_api_v1_tikhub_user_get_endpoint_info_get",
        "GET",
        "/api/v1/tikhub/user/get_endpoint_info",
        "tikhub",
        "pricing",
    ),
    TikHubEndpoint(
        "calculate_price_api_v1_tikhub_user_calculate_price_get",
        "GET",
        "/api/v1/tikhub/user/calculate_price",
        "tikhub",
        "pricing",
    ),
)

_ENDPOINTS_BY_KEY = {endpoint.key: endpoint for endpoint in TIKHUB_ENDPOINTS}
_ENDPOINTS_BY_PATH = {endpoint.path: endpoint for endpoint in TIKHUB_ENDPOINTS}

if len(_ENDPOINTS_BY_KEY) != len(TIKHUB_ENDPOINTS):
    raise RuntimeError("TikHub endpoint keys must be unique")
if len(_ENDPOINTS_BY_PATH) != len(TIKHUB_ENDPOINTS):
    raise RuntimeError("TikHub endpoint paths must be unique")


def endpoint_by_key(key: str) -> TikHubEndpoint:
    try:
        return _ENDPOINTS_BY_KEY[key]
    except KeyError as exc:
        raise LookupError(f"unregistered TikHub endpoint key: {key}") from exc


def endpoint_by_path(path: str) -> TikHubEndpoint:
    try:
        return _ENDPOINTS_BY_PATH[path]
    except KeyError as exc:
        raise LookupError(f"unregistered TikHub endpoint path: {path}") from exc
