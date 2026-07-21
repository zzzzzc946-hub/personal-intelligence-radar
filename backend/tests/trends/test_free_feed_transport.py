from dataclasses import dataclass

import pytest

from pir.trends.free_feed import FreeFeedFetchError, SafeFeedFetcher


@dataclass(frozen=True)
class _Response:
    status_code: int
    headers: dict[str, str]
    content: bytes


class _Resolver:
    def __init__(self, answers: dict[str, tuple[str, ...]]) -> None:
        self._answers = answers
        self.hosts: list[str] = []

    def resolve(self, host: str) -> tuple[str, ...]:
        self.hosts.append(host)
        return self._answers[host]


class _Transport:
    def __init__(self, responses: dict[tuple[str, str], _Response]) -> None:
        self._responses = responses
        self.calls: list[tuple[str, str]] = []

    def get(self, url: str, address: str, timeout_seconds: float) -> _Response:
        self.calls.append((url, address))
        return self._responses[(url, address)]


def test_fetcher_binds_public_dns_answer_to_the_connection() -> None:
    resolver = _Resolver({"feeds.example": ("8.8.8.8",)})
    transport = _Transport(
        {
            ("https://feeds.example/feed.xml", "8.8.8.8"): _Response(
                200,
                {},
                b"<rss version='2.0'><channel/></rss>",
            )
        }
    )

    body = SafeFeedFetcher(resolver, transport).fetch("https://feeds.example/feed.xml")

    assert body == b"<rss version='2.0'><channel/></rss>"
    assert transport.calls == [("https://feeds.example/feed.xml", "8.8.8.8")]


@pytest.mark.parametrize(
    ("url", "answers", "error_code"),
    [
        ("http://feeds.example/feed.xml", {}, "invalid_url"),
        ("https://user:pass@feeds.example/feed.xml", {}, "invalid_url"),
        ("https://feeds.example/feed.xml#part", {}, "invalid_url"),
        ("https://feeds.example/feed.xml", {"feeds.example": ("127.0.0.1",)}, "unsafe_address"),
        ("https://feeds.example/feed.xml", {"feeds.example": ("10.0.0.1",)}, "unsafe_address"),
        (
            "https://feeds.example/feed.xml",
            {"feeds.example": ("8.8.8.8", "10.0.0.1")},
            "unsafe_address",
        ),
    ],
)
def test_fetcher_rejects_invalid_urls_and_non_global_addresses(
    url: str,
    answers: dict[str, tuple[str, ...]],
    error_code: str,
) -> None:
    with pytest.raises(FreeFeedFetchError) as error:
        SafeFeedFetcher(_Resolver(answers), _Transport({})).fetch(url)

    assert error.value.error_code == error_code


def test_fetcher_revalidates_and_rebinds_each_redirect_target() -> None:
    resolver = _Resolver({"feeds.example": ("8.8.8.8",), "cdn.example": ("1.1.1.1",)})
    transport = _Transport(
        {
            ("https://feeds.example/feed.xml", "8.8.8.8"): _Response(
                302,
                {"location": "https://cdn.example/final.xml"},
                b"",
            ),
            ("https://cdn.example/final.xml", "1.1.1.1"): _Response(200, {}, b"<feed/>"),
        }
    )

    assert (
        SafeFeedFetcher(resolver, transport).fetch("https://feeds.example/feed.xml") == b"<feed/>"
    )
    assert resolver.hosts == ["feeds.example", "cdn.example"]
    assert transport.calls == [
        ("https://feeds.example/feed.xml", "8.8.8.8"),
        ("https://cdn.example/final.xml", "1.1.1.1"),
    ]


def test_fetcher_rejects_oversized_response_before_parsing() -> None:
    resolver = _Resolver({"feeds.example": ("8.8.8.8",)})
    transport = _Transport(
        {("https://feeds.example/feed.xml", "8.8.8.8"): _Response(200, {}, b"x" * 11)}
    )

    with pytest.raises(FreeFeedFetchError, match="response_too_large"):
        SafeFeedFetcher(resolver, transport, response_size_limit=10).fetch(
            "https://feeds.example/feed.xml"
        )
