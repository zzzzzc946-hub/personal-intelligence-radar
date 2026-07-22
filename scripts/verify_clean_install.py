import argparse
import socket
import subprocess
import tempfile
import time
import urllib.request
import venv
from pathlib import Path


def executable(root: Path, name: str) -> Path:
    return root / "bin" / name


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
            if wait_for_response(f"http://127.0.0.1:{port}/") != 200:
                raise RuntimeError("static application check failed")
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
    print("clean-install verification passed: migration, health, static")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
