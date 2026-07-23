import subprocess
import sys
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from types import SimpleNamespace


def load_cleanup_process() -> object:
    script = Path("scripts/verify_clean_install.py")
    spec = spec_from_file_location("verify_clean_install", script)
    assert spec is not None and spec.loader is not None
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.cleanup_process


def load_verify_clean_install() -> object:
    script = Path("scripts/verify_clean_install.py")
    spec = spec_from_file_location("verify_clean_install", script)
    assert spec is not None and spec.loader is not None
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_clean_install_command_requires_exactly_one_wheel(tmp_path: Path) -> None:
    result = subprocess.run(
        [
            sys.executable,
            "scripts/verify_clean_install.py",
            "--wheel",
            str(tmp_path / "missing.whl"),
        ],
        capture_output=True,
        text=True,
    )

    assert result.returncode == 2
    assert "wheel 不存在" in result.stderr


def test_cleanup_kills_process_when_terminate_times_out() -> None:
    class Process:
        def __init__(self) -> None:
            self.calls: list[str] = []

        def terminate(self) -> None:
            self.calls.append("terminate")

        def wait(self, timeout: int | None = None) -> None:
            self.calls.append(f"wait:{timeout}")
            if self.calls == ["terminate", "wait:5"]:
                raise subprocess.TimeoutExpired("pir", 5)

        def kill(self) -> None:
            self.calls.append("kill")

    process = Process()
    load_cleanup_process()(process)

    assert process.calls == ["terminate", "wait:5", "kill", "wait:None"]


def test_static_application_verification_rejects_json_asset_fallback() -> None:
    module = load_verify_clean_install()
    seen_urls: list[str] = []

    def fetch(url: str) -> object:
        seen_urls.append(url)
        if url == "http://127.0.0.1:8910/":
            return SimpleNamespace(
                status=200,
                content_type="text/html; charset=utf-8",
                body=(
                    b'<link rel="icon" type="image/svg+xml" href="/favicon.svg">'
                    b'<link rel="modulepreload" href="/assets/chunk.js">'
                    b'<script type="module" src="/assets/app.js"></script>'
                ),
            )
        if url == "http://127.0.0.1:8910/favicon.svg":
            return SimpleNamespace(
                status=200,
                content_type="image/svg+xml",
                body=b"<svg></svg>",
            )
        if url == "http://127.0.0.1:8910/assets/chunk.js":
            return SimpleNamespace(
                status=200,
                content_type="text/javascript; charset=utf-8",
                body=b"console.log('chunk')",
            )
        return SimpleNamespace(status=200, content_type="application/json", body=b'{"detail":"no"}')

    assert module.verify_static_application("http://127.0.0.1:8910", fetch) == [
        "asset /assets/app.js returned application/json"
    ]
    assert seen_urls == [
        "http://127.0.0.1:8910/",
        "http://127.0.0.1:8910/favicon.svg",
        "http://127.0.0.1:8910/assets/chunk.js",
        "http://127.0.0.1:8910/assets/app.js",
    ]
