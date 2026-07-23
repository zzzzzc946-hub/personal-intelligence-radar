import argparse
import socket
import subprocess
import tempfile
import time
import urllib.request
import venv
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path


@dataclass(frozen=True)
class HttpResponse:
    status: int
    content_type: str
    body: bytes


class AssetReferenceParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.paths: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        if tag == "script" and attributes.get("type") == "module":
            self._add(attributes.get("src"))
        link_rels = set((attributes.get("rel") or "").split())
        if tag == "link" and link_rels.intersection({"stylesheet", "modulepreload", "icon"}):
            self._add(attributes.get("href"))

    def _add(self, value: str | None) -> None:
        if value is not None and value.startswith("/") and not value.startswith("//"):
            self.paths.append(value)


def executable(root: Path, name: str) -> Path:
    return root / "bin" / name


def index_asset_paths(index_html: str) -> list[str]:
    parser = AssetReferenceParser()
    parser.feed(index_html)
    return parser.paths


def fetch(url: str) -> HttpResponse:
    with urllib.request.urlopen(url, timeout=5) as response:
        return HttpResponse(
            status=response.status,
            content_type=response.headers.get_content_type(),
            body=response.read(),
        )


def run(command: tuple[str, ...]) -> None:
    subprocess.run(command, check=True, capture_output=True, text=True)


def wait_for_response(url: str) -> int:
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=1) as response:
                return response.status
        except OSError:
            time.sleep(0.1)
    raise RuntimeError("loopback service did not become ready")


def cleanup_process(process: subprocess.Popen[bytes]) -> None:
    process.terminate()
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


def verify_static_application(base_url: str, fetch_response: object = fetch) -> list[str]:
    errors: list[str] = []
    index = fetch_response(f"{base_url}/")
    if index.status != 200:
        return [f"index returned {index.status}"]
    index_content_type = index.content_type.split(";", 1)[0]
    if index_content_type != "text/html":
        errors.append(f"index returned {index.content_type}")

    index_html = index.body.decode("utf-8")
    for path in index_asset_paths(index_html):
        asset = fetch_response(f"{base_url}{path}")
        if path.endswith(".css"):
            expected_type = "text/css"
        elif path.endswith(".svg"):
            expected_type = "image/svg+xml"
        else:
            expected_type = "text/javascript"
        allowed_types = {expected_type}
        if path.endswith(".js"):
            allowed_types.add("application/javascript")
        if asset.status != 200:
            errors.append(f"asset {path} returned {asset.status}")
        elif asset.content_type.split(";", 1)[0] not in allowed_types:
            errors.append(f"asset {path} returned {asset.content_type}")
    return errors


def verify(wheel: Path) -> None:
    with tempfile.TemporaryDirectory(prefix="pir-clean-install-") as directory:
        root = Path(directory)
        venv.EnvBuilder(with_pip=True).create(root / "venv")
        python = executable(root / "venv", "python")
        pir = executable(root / "venv", "pir")
        database_url = f"sqlite:///{root / 'data' / 'pir.db'}"
        run((str(python), "-m", "pip", "install", "--disable-pip-version-check", str(wheel)))
        run((str(pir), "migrate", "--database-url", database_url))

        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            port = listener.getsockname()[1]
        process = subprocess.Popen(
            (
                str(pir),
                "serve",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
                "--database-url",
                database_url,
            ),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            if wait_for_response(f"http://127.0.0.1:{port}/api/v1/health") != 200:
                raise RuntimeError("health check failed")
            static_errors = verify_static_application(f"http://127.0.0.1:{port}")
            if static_errors:
                raise RuntimeError("\n".join(static_errors))
        finally:
            cleanup_process(process)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--wheel", action="append", type=Path, required=True)
    args = parser.parse_args()
    if len(args.wheel) != 1:
        parser.error("需要恰好一个 wheel")
    wheel = args.wheel[0]
    if not wheel.is_file():
        parser.error("wheel 不存在")
    try:
        verify(wheel)
    except (OSError, RuntimeError, subprocess.CalledProcessError):
        print("clean-install verification failed", file=__import__("sys").stderr)
        return 1
    print("clean-install verification passed: migration, health, static assets")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
