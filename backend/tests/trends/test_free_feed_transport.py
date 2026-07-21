from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from threading import Event

import pytest

from pir.trends.free_feed import (
    FreeFeedFetchError,
    SafeFeedFetcher,
    SystemResolver,
    TlsBoundTransport,
)


@dataclass(frozen=True)
class _Response:
    status_code: int
    headers: dict[str, str]
    content: bytes


class _Resolver:
    def __init__(self, answers: dict[str, tuple[str, ...]]) -> None:
        self._answers = answers
        self.hosts: list[str] = []

    def resolve(self, host: str, timeout_seconds: float) -> tuple[str, ...]:
        assert timeout_seconds > 0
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
            {"feeds.example": ("239.255.255.250",)},
            "unsafe_address",
        ),
        ("https://feeds.example/feed.xml", {"feeds.example": ("ff02::1",)}, "unsafe_address"),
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


def test_fetcher_rejects_redirects_beyond_the_limit() -> None:
    resolver = _Resolver({"feeds.example": ("8.8.8.8",)})
    transport = _Transport(
        {
            ("https://feeds.example/feed.xml", "8.8.8.8"): _Response(
                302, {"location": "https://feeds.example/again.xml"}, b""
            )
        }
    )

    with pytest.raises(FreeFeedFetchError) as error:
        SafeFeedFetcher(resolver, transport, max_redirects=0).fetch(
            "https://feeds.example/feed.xml"
        )

    assert error.value.error_code == "redirect_limit"


def test_fetcher_rejects_non_success_http_status() -> None:
    resolver = _Resolver({"feeds.example": ("8.8.8.8",)})
    transport = _Transport(
        {("https://feeds.example/feed.xml", "8.8.8.8"): _Response(503, {}, b"unavailable")}
    )

    with pytest.raises(FreeFeedFetchError) as error:
        SafeFeedFetcher(resolver, transport).fetch("https://feeds.example/feed.xml")

    assert error.value.error_code == "http_503"


def test_fetcher_enforces_total_deadline_across_dns_resolution() -> None:
    clock = _Clock()
    resolver = _SlowResolver(clock, elapsed=11)
    transport = _Transport({})

    with pytest.raises(FreeFeedFetchError) as error:
        SafeFeedFetcher(resolver, transport, clock=clock).fetch("https://feeds.example/feed.xml")

    assert error.value.error_code == "timeout"
    assert resolver.timeouts == [10]
    assert transport.calls == []


def test_tls_transport_enforces_its_total_deadline_after_request_phase() -> None:
    clock = _Clock()
    transport = TlsBoundTransport(
        clock=clock,
        connection_factory=lambda _host, _address, _deadline: _SlowConnection(
            clock, after_request=11
        ),
    )

    with pytest.raises(FreeFeedFetchError) as error:
        transport.get("https://feeds.example/feed.xml", "8.8.8.8", timeout_seconds=10)

    assert error.value.error_code == "timeout"


def test_tls_transport_enforces_its_total_deadline_after_each_body_read() -> None:
    clock = _Clock()
    transport = TlsBoundTransport(
        clock=clock,
        connection_factory=lambda _host, _address, _deadline: _SlowConnection(clock, after_read=11),
    )

    with pytest.raises(FreeFeedFetchError) as error:
        transport.get("https://feeds.example/feed.xml", "8.8.8.8", timeout_seconds=10)

    assert error.value.error_code == "timeout"


def test_tls_transport_updates_socket_timeout_before_each_blocking_phase() -> None:
    clock = _Clock()
    connection = _SlowConnection(clock, after_request=9)
    transport = TlsBoundTransport(
        clock=clock,
        connection_factory=lambda _host, _address, _deadline: connection,
    )

    transport.get("https://feeds.example/feed.xml", "8.8.8.8", timeout_seconds=10)

    assert connection.timeouts == [10, 1, 1, 1]


def test_tls_transport_aborts_blocked_response_headers_at_the_total_deadline() -> None:
    connection = _BlockingConnection(block_phase="headers")
    transport = TlsBoundTransport(
        connection_factory=lambda _host, _address, _deadline: connection,
    )

    with ThreadPoolExecutor(max_workers=1) as caller:
        future = caller.submit(transport.get, "https://feeds.example/feed.xml", "8.8.8.8", 0.05)
        assert connection.entered.wait(timeout=0.2)
        try:
            with pytest.raises(FreeFeedFetchError, match="timeout"):
                future.result(timeout=0.2)
            assert connection.aborted.is_set()
            assert connection.closed.is_set()
        finally:
            connection.release.set()


def test_tls_transport_aborts_blocked_body_read_at_the_total_deadline() -> None:
    connection = _BlockingConnection(block_phase="body")
    transport = TlsBoundTransport(
        connection_factory=lambda _host, _address, _deadline: connection,
    )

    with ThreadPoolExecutor(max_workers=1) as caller:
        future = caller.submit(transport.get, "https://feeds.example/feed.xml", "8.8.8.8", 0.05)
        assert connection.entered.wait(timeout=0.2)
        try:
            with pytest.raises(FreeFeedFetchError, match="timeout"):
                future.result(timeout=0.2)
            assert connection.aborted.is_set()
            assert connection.closed.is_set()
        finally:
            connection.release.set()


def test_system_resolver_reuses_a_bounded_injected_executor_after_timeouts() -> None:
    executor = _NeverCompletingExecutor()
    resolver = SystemResolver(executor=executor)

    for _ in range(2):
        with pytest.raises(FreeFeedFetchError, match="timeout"):
            resolver.resolve("feeds.example", timeout_seconds=0.001)

    assert executor.submissions == 2
    assert executor.shutdown_calls == 0
    assert all(future.cancelled() for future in executor.futures)


def test_fetcher_preserves_brackets_for_a_global_ipv6_literal() -> None:
    transport = _Transport(
        {
            ("https://[2001:4860:4860::8888]/feed.xml", "2001:4860:4860::8888"): _Response(
                200, {}, b"<feed/>"
            )
        }
    )

    assert (
        SafeFeedFetcher(
            _Resolver({"2001:4860:4860::8888": ("2001:4860:4860::8888",)}), transport
        ).fetch("https://[2001:4860:4860::8888]/feed.xml")
        == b"<feed/>"
    )
    assert transport.calls == [("https://[2001:4860:4860::8888]/feed.xml", "2001:4860:4860::8888")]


class _Clock:
    def __init__(self) -> None:
        self.value = 0.0

    def __call__(self) -> float:
        return self.value


class _SlowResolver:
    def __init__(self, clock: _Clock, elapsed: float) -> None:
        self._clock = clock
        self._elapsed = elapsed
        self.timeouts: list[float] = []

    def resolve(self, host: str, timeout_seconds: float) -> tuple[str, ...]:
        assert host == "feeds.example"
        self.timeouts.append(timeout_seconds)
        self._clock.value += self._elapsed
        return ("8.8.8.8",)


class _SlowConnection:
    def __init__(self, clock: _Clock, *, after_request: float = 0, after_read: float = 0) -> None:
        self._clock = clock
        self._after_request = after_request
        self._after_read = after_read
        self._response = _SlowResponse(clock, after_read)
        self.timeouts: list[float] = []

    def set_timeout(self, timeout_seconds: float) -> None:
        self.timeouts.append(timeout_seconds)

    def request(self, *_: object, **__: object) -> None:
        self._clock.value += self._after_request

    def getresponse(self) -> "_SlowResponse":
        return self._response

    def close(self) -> None:
        pass

    def abort(self) -> None:
        self.close()


class _SlowResponse:
    status = 200

    def __init__(self, clock: _Clock, after_read: float) -> None:
        self._clock = clock
        self._after_read = after_read
        self._read = False

    def getheader(self, _: str) -> None:
        return None

    def getheaders(self) -> list[tuple[str, str]]:
        return []

    def read(self, _: int) -> bytes:
        if self._read:
            return b""
        self._read = True
        self._clock.value += self._after_read
        return b"x"


class _BlockingConnection:
    def __init__(self, *, block_phase: str) -> None:
        self._block_phase = block_phase
        self.entered = Event()
        self.release = Event()
        self.aborted = Event()
        self.closed = Event()
        self._response = _BlockingResponse(self)

    def set_timeout(self, _: float) -> None:
        pass

    def request(self, *_: object, **__: object) -> None:
        pass

    def getresponse(self) -> "_BlockingResponse":
        if self._block_phase == "headers":
            self.entered.set()
            self.release.wait()
        return self._response

    def close(self) -> None:
        self.closed.set()

    def abort(self) -> None:
        self.aborted.set()
        self.release.set()
        self.close()


class _BlockingResponse:
    status = 200

    def __init__(self, connection: _BlockingConnection) -> None:
        self._connection = connection
        self._read = False

    def getheader(self, _: str) -> None:
        return None

    def getheaders(self) -> list[tuple[str, str]]:
        return []

    def read(self, _: int) -> bytes:
        if self._read:
            return b""
        self._read = True
        if self._connection._block_phase == "body":
            self._connection.entered.set()
            self._connection.release.wait()
        return b"x"


class _NeverCompletingExecutor:
    def __init__(self) -> None:
        self.submissions = 0
        self.shutdown_calls = 0
        self.futures: list[Future[object]] = []

    def submit(self, *_: object, **__: object) -> Future[object]:
        self.submissions += 1
        future: Future[object] = Future()
        self.futures.append(future)
        return future

    def shutdown(self, *_: object, **__: object) -> None:
        self.shutdown_calls += 1
