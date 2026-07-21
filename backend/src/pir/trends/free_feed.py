import http.client
import ipaddress
import socket
import ssl
import time
from collections.abc import Callable, Mapping
from concurrent.futures import Executor, ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeoutError
from dataclasses import dataclass
from typing import Protocol
from urllib.parse import urljoin, urlsplit, urlunsplit


class FreeFeedFetchError(RuntimeError):
    def __init__(self, error_code: str) -> None:
        super().__init__(error_code)
        self.error_code = error_code


_DNS_EXECUTOR = ThreadPoolExecutor(max_workers=4, thread_name_prefix="free-feed-dns")
_TRANSPORT_EXECUTOR = ThreadPoolExecutor(max_workers=4, thread_name_prefix="free-feed-io")


class Resolver(Protocol):
    def resolve(self, host: str, timeout_seconds: float) -> tuple[str, ...]: ...


@dataclass(frozen=True)
class FeedResponse:
    status_code: int
    headers: Mapping[str, str]
    content: bytes


class BoundTransport(Protocol):
    def get(self, url: str, address: str, timeout_seconds: float) -> FeedResponse: ...


class _HTTPSResponse(Protocol):
    status: int

    def getheader(self, name: str) -> str | None: ...

    def getheaders(self) -> list[tuple[str, str]]: ...

    def read(self, amount: int) -> bytes: ...


class _HTTPSConnection(Protocol):
    def set_timeout(self, timeout_seconds: float) -> None: ...

    def request(self, method: str, url: str, *, headers: Mapping[str, str]) -> None: ...

    def getresponse(self) -> _HTTPSResponse: ...

    def close(self) -> None: ...

    def abort(self) -> None: ...


class _Deadline:
    def __init__(self, clock: Callable[[], float], timeout_seconds: float) -> None:
        self._clock = clock
        self._ends_at = clock() + timeout_seconds

    def remaining(self) -> float:
        remaining = self._ends_at - self._clock()
        if remaining <= 0:
            raise FreeFeedFetchError("timeout")
        return remaining


class SystemResolver:
    def __init__(self, *, executor: Executor | None = None) -> None:
        self._executor = executor or _DNS_EXECUTOR

    def resolve(self, host: str, timeout_seconds: float) -> tuple[str, ...]:
        try:
            future = self._executor.submit(socket.getaddrinfo, host, 443, type=socket.SOCK_STREAM)
            values = future.result(timeout=timeout_seconds)
        except FutureTimeoutError as exc:
            future.cancel()
            raise FreeFeedFetchError("timeout") from exc
        except socket.gaierror as exc:
            raise FreeFeedFetchError("dns_error") from exc
        addresses = tuple(dict.fromkeys(str(value[4][0]) for value in values))
        if not addresses:
            raise FreeFeedFetchError("dns_error")
        return addresses


class _BoundHTTPSConnection(http.client.HTTPSConnection):
    def __init__(self, host: str, address: str, deadline: _Deadline) -> None:
        self._ssl_context = ssl.create_default_context()
        self._deadline = deadline
        self._server_hostname = host
        authority = f"[{host}]" if ":" in host else host
        super().__init__(
            host=authority,
            port=443,
            timeout=deadline.remaining(),
            context=self._ssl_context,
        )
        self._address = address

    def connect(self) -> None:
        timeout = self._deadline.remaining()
        sock = socket.create_connection((self._address, self.port), timeout)
        self._deadline.remaining()
        sock.settimeout(self._deadline.remaining())
        self.sock = self._ssl_context.wrap_socket(sock, server_hostname=self._server_hostname)
        self.sock.settimeout(self._deadline.remaining())

    def set_timeout(self, timeout_seconds: float) -> None:
        self.timeout = timeout_seconds
        if self.sock is not None:
            self.sock.settimeout(timeout_seconds)

    def abort(self) -> None:
        if self.sock is not None:
            try:
                self.sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
        self.close()


class TlsBoundTransport:
    def __init__(
        self,
        *,
        response_size_limit: int = 2_000_000,
        clock: Callable[[], float] = time.monotonic,
        connection_factory: Callable[[str, str, _Deadline], _HTTPSConnection] = (
            _BoundHTTPSConnection
        ),
    ) -> None:
        self._response_size_limit = response_size_limit
        self._clock = clock
        self._connection_factory = connection_factory

    def get(self, url: str, address: str, timeout_seconds: float) -> FeedResponse:
        parsed = urlsplit(url)
        host = parsed.hostname
        if host is None:
            raise FreeFeedFetchError("invalid_url")
        target = urlunsplit(("", "", parsed.path or "/", parsed.query, ""))
        deadline = _Deadline(self._clock, timeout_seconds)
        connection = self._connection_factory(host, address, deadline)
        future = _TRANSPORT_EXECUTOR.submit(self._get_with_connection, connection, target, deadline)
        try:
            return future.result(timeout=deadline.remaining())
        except FutureTimeoutError as exc:
            future.cancel()
            connection.abort()
            raise FreeFeedFetchError("timeout") from exc
        except FreeFeedFetchError:
            connection.abort()
            raise
        except (OSError, http.client.HTTPException, ValueError) as exc:
            connection.abort()
            raise FreeFeedFetchError("transport_error") from exc

    def _get_with_connection(
        self,
        connection: _HTTPSConnection,
        target: str,
        deadline: _Deadline,
    ) -> FeedResponse:
        try:
            connection.set_timeout(deadline.remaining())
            connection.request(
                "GET",
                target,
                headers={"Accept": "application/rss+xml, application/atom+xml"},
            )
            connection.set_timeout(deadline.remaining())
            response = connection.getresponse()
            deadline.remaining()
            content_length = response.getheader("Content-Length")
            if content_length is not None and int(content_length) > self._response_size_limit:
                raise FreeFeedFetchError("response_too_large")
            chunks: list[bytes] = []
            size = 0
            while True:
                connection.set_timeout(deadline.remaining())
                chunk = response.read(min(65_536, self._response_size_limit + 1 - size))
                deadline.remaining()
                if not chunk:
                    break
                size += len(chunk)
                if size > self._response_size_limit:
                    raise FreeFeedFetchError("response_too_large")
                chunks.append(chunk)
            return FeedResponse(
                status_code=response.status,
                headers={key.lower(): value for key, value in response.getheaders()},
                content=b"".join(chunks),
            )
        except FreeFeedFetchError:
            raise
        except TimeoutError as exc:
            raise FreeFeedFetchError("timeout") from exc
        except (OSError, http.client.HTTPException, ValueError) as exc:
            raise FreeFeedFetchError("transport_error") from exc
        finally:
            connection.close()


class SafeFeedFetcher:
    def __init__(
        self,
        resolver: Resolver | None = None,
        transport: BoundTransport | None = None,
        *,
        timeout_seconds: float = 10.0,
        response_size_limit: int = 2_000_000,
        max_redirects: int = 3,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if timeout_seconds <= 0 or response_size_limit <= 0 or max_redirects < 0:
            raise ValueError("free feed limits must be positive")
        self._resolver = resolver or SystemResolver()
        self._transport = transport or TlsBoundTransport(response_size_limit=response_size_limit)
        self._timeout_seconds = timeout_seconds
        self._response_size_limit = response_size_limit
        self._max_redirects = max_redirects
        self._clock = clock

    def fetch(self, endpoint: str) -> bytes:
        url = self._normalize_url(endpoint)
        deadline = self._clock() + self._timeout_seconds
        for redirect_count in range(self._max_redirects + 1):
            remaining = self._remaining(deadline)
            address = self._resolve_public_address(url, remaining)
            try:
                response = self._transport.get(url, address, self._remaining(deadline))
            except FreeFeedFetchError:
                raise
            except (OSError, TimeoutError) as exc:
                raise FreeFeedFetchError("transport_error") from exc
            if len(response.content) > self._response_size_limit:
                raise FreeFeedFetchError("response_too_large")
            if response.status_code in {301, 302, 303, 307, 308}:
                if redirect_count == self._max_redirects:
                    raise FreeFeedFetchError("redirect_limit")
                location = response.headers.get("location")
                if not location:
                    raise FreeFeedFetchError("redirect_invalid")
                url = self._normalize_url(urljoin(url, location))
                continue
            if response.status_code < 200 or response.status_code >= 300:
                raise FreeFeedFetchError(f"http_{response.status_code}")
            return response.content
        raise AssertionError("redirect loop exhausted")

    def _resolve_public_address(self, url: str, timeout_seconds: float) -> str:
        host = urlsplit(url).hostname
        if host is None:
            raise FreeFeedFetchError("invalid_url")
        addresses = []
        for address in self._resolver.resolve(host, timeout_seconds):
            try:
                parsed = ipaddress.ip_address(address)
            except ValueError as exc:
                raise FreeFeedFetchError("dns_error") from exc
            if (
                not parsed.is_global
                or parsed.is_loopback
                or parsed.is_private
                or parsed.is_link_local
                or parsed.is_multicast
                or parsed.is_unspecified
                or parsed.is_reserved
            ):
                raise FreeFeedFetchError("unsafe_address")
            addresses.append(str(parsed))
        if not addresses:
            raise FreeFeedFetchError("dns_error")
        return addresses[0]

    def _remaining(self, deadline: float) -> float:
        remaining = deadline - self._clock()
        if remaining <= 0:
            raise FreeFeedFetchError("timeout")
        return remaining

    @staticmethod
    def _normalize_url(value: str) -> str:
        parsed = urlsplit(value)
        if (
            parsed.scheme.lower() != "https"
            or not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
            or parsed.fragment
            or parsed.port not in {None, 443}
        ):
            raise FreeFeedFetchError("invalid_url")
        host = parsed.hostname.lower()
        authority_host = f"[{host}]" if ":" in host else host
        authority = authority_host if parsed.port is None else f"{authority_host}:{parsed.port}"
        return urlunsplit(("https", authority, parsed.path or "/", parsed.query, ""))
