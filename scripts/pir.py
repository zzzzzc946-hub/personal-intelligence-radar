#!/usr/bin/env python3
from __future__ import annotations

import os
import shutil
import signal
import subprocess
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Protocol

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_UV_CACHE = Path(os.getenv("TMPDIR", "/tmp")) / "pir-uv-cache"


class CommandResult(Protocol):
    returncode: int


class Runner(Protocol):
    def __call__(
        self,
        command: Sequence[str],
        *,
        cwd: Path,
        env: Mapping[str, str],
        check: bool,
    ) -> CommandResult: ...


class ChildProcess(Protocol):
    def poll(self) -> int | None: ...
    def terminate(self) -> None: ...
    def wait(self, timeout: float | None = None) -> int: ...
    def kill(self) -> None: ...


PopenFactory = Callable[..., ChildProcess]
Command = tuple[str, ...]


class _ShutdownSignal(Exception):
    def __init__(self, signum: int) -> None:
        self.signum = signum


SETUP_COMMANDS: tuple[Command, ...] = (
    ("uv", "sync", "--all-groups", "--locked"),
    ("pnpm", "--dir", "frontend", "install", "--frozen-lockfile"),
    ("uv", "run", "alembic", "upgrade", "head"),
)

VERIFY_COMMANDS: tuple[Command, ...] = (
    ("uv", "lock", "--check"),
    ("uv", "run", "pytest", "backend/tests", "-q", "-W", "error"),
    ("uv", "run", "ruff", "check", "backend", "scripts"),
    ("uv", "run", "ruff", "format", "--check", "backend", "scripts"),
    ("uv", "run", "mypy", "backend/src"),
    ("uv", "run", "alembic", "upgrade", "head"),
    ("uv", "run", "alembic", "check"),
    ("pnpm", "--dir", "frontend", "api:generate"),
    (
        "git",
        "diff",
        "--exit-code",
        "--",
        "frontend/openapi.json",
        "frontend/src/api/schema.d.ts",
    ),
    ("pnpm", "--dir", "frontend", "test", "--run"),
    ("pnpm", "--dir", "frontend", "lint"),
    ("pnpm", "--dir", "frontend", "typecheck"),
    ("pnpm", "--dir", "frontend", "build"),
)

BACKEND_COMMAND: Command = (
    "uv",
    "run",
    "uvicorn",
    "pir.main:app",
    "--app-dir",
    "backend/src",
    "--host",
    "127.0.0.1",
    "--port",
    "8765",
)
FRONTEND_COMMAND: Command = (
    "pnpm",
    "--dir",
    "frontend",
    "dev",
    "--host",
    "127.0.0.1",
)


def _environment() -> dict[str, str]:
    environment = dict(os.environ)
    environment.setdefault("UV_CACHE_DIR", str(DEFAULT_UV_CACHE))
    return environment


def _require_tools(names: Sequence[str]) -> bool:
    missing = [name for name in names if shutil.which(name) is None]
    if not missing:
        return True
    print(
        f"缺少运行工具: {', '.join(missing)}。请先安装后重新运行。",
        file=sys.stderr,
    )
    return False


def _run_commands(commands: Sequence[Command], runner: Runner) -> int:
    environment = _environment()
    for command in commands:
        print(f"+ {' '.join(command)}")
        try:
            result = runner(command, cwd=ROOT, env=environment, check=False)
        except FileNotFoundError:
            print(f"无法执行 {command[0]}: 程序不存在。", file=sys.stderr)
            return 127
        if result.returncode != 0:
            print(
                f"命令失败 (exit {result.returncode}): {' '.join(command)}",
                file=sys.stderr,
            )
            return result.returncode
    return 0


def setup(runner: Runner = subprocess.run) -> int:
    if not _require_tools(("uv", "node", "pnpm")):
        return 127
    return _run_commands(SETUP_COMMANDS, runner)


def verify(runner: Runner = subprocess.run) -> int:
    if not _require_tools(("uv", "node", "pnpm", "git")):
        return 127
    return _run_commands(VERIFY_COMMANDS, runner)


def _stop_process(process: ChildProcess) -> None:
    if process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=5)


def _stop_all(processes: Sequence[ChildProcess]) -> None:
    for process in processes:
        _stop_process(process)


def dev(
    popen: PopenFactory = subprocess.Popen,
    *,
    runner: Runner = subprocess.run,
) -> int:
    if not _require_tools(("uv", "node", "pnpm")):
        return 127
    migration_result = _run_commands((SETUP_COMMANDS[-1],), runner)
    if migration_result != 0:
        return migration_result

    environment = _environment()
    processes: list[ChildProcess] = []
    previous_handlers: dict[int, object] = {}

    def request_shutdown(signum: int, _frame: object) -> None:
        raise _ShutdownSignal(signum)

    for signum in (signal.SIGINT, signal.SIGTERM):
        try:
            previous_handlers[signum] = signal.signal(signum, request_shutdown)
        except ValueError:
            break
    try:
        for command in (BACKEND_COMMAND, FRONTEND_COMMAND):
            print(f"+ {' '.join(command)}")
            processes.append(popen(command, cwd=ROOT, env=environment))
        while True:
            for process in processes:
                returncode = process.poll()
                if returncode is not None:
                    _stop_all(processes)
                    return returncode
            time.sleep(0.1)
    except KeyboardInterrupt:
        print("\n正在停止 PIR 本地服务。")
        _stop_all(processes)
        return 130
    except _ShutdownSignal as exc:
        print("\n正在停止 PIR 本地服务。")
        _stop_all(processes)
        return 128 + exc.signum
    except FileNotFoundError as exc:
        _stop_all(processes)
        print(f"无法启动本地服务: {exc.filename or '程序不存在'}。", file=sys.stderr)
        return 127
    finally:
        for signum, previous in previous_handlers.items():
            signal.signal(signum, previous)


def main(argv: Sequence[str] | None = None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    if len(arguments) != 1 or arguments[0] not in {"setup", "dev", "verify"}:
        print("用法: python3 scripts/pir.py setup|dev|verify", file=sys.stderr)
        return 2
    command = arguments[0]
    if command == "setup":
        return setup()
    if command == "dev":
        return dev()
    return verify()


if __name__ == "__main__":
    raise SystemExit(main())
