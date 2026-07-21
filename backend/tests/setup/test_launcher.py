import importlib.util
import os
from collections.abc import Sequence
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

ROOT = Path(__file__).parents[3]
LAUNCHER_PATH = ROOT / "scripts" / "pir.py"


def load_launcher() -> ModuleType:
    spec = importlib.util.spec_from_file_location("pir_launcher", LAUNCHER_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Result:
    def __init__(self, returncode: int = 0) -> None:
        self.returncode = returncode


class RecordingRunner:
    def __init__(self, returncodes: Sequence[int] = ()) -> None:
        self.commands: list[tuple[str, ...]] = []
        self.environments: list[dict[str, str]] = []
        self.returncodes = iter(returncodes)

    def __call__(self, command: Sequence[str], **kwargs: Any) -> Result:
        self.commands.append(tuple(command))
        self.environments.append(kwargs["env"])
        return Result(next(self.returncodes, 0))


@pytest.fixture
def launcher(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    module = load_launcher()
    monkeypatch.setattr(module.shutil, "which", lambda _name: "/usr/bin/tool")
    return module


def test_setup_runs_locked_installs_and_migration(launcher: ModuleType) -> None:
    runner = RecordingRunner()

    assert launcher.setup(runner) == 0
    assert runner.commands == [
        ("uv", "sync", "--all-groups", "--locked"),
        ("pnpm", "--dir", "frontend", "install", "--frozen-lockfile"),
        ("uv", "run", "alembic", "upgrade", "head"),
    ]


def test_verify_runs_backend_frontend_and_generated_contract_gates(launcher: ModuleType) -> None:
    runner = RecordingRunner()

    assert launcher.verify(runner) == 0
    assert ("uv", "run", "pytest", "backend/tests", "-q", "-W", "error") in runner.commands
    assert ("pnpm", "--dir", "frontend", "build") in runner.commands
    assert ("pnpm", "--dir", "frontend", "api:generate") in runner.commands
    assert (
        "git",
        "diff",
        "--exit-code",
        "--",
        "frontend/openapi.json",
        "frontend/src/api/schema.d.ts",
    ) in runner.commands


def test_returns_first_child_failure_without_running_later_commands(launcher: ModuleType) -> None:
    runner = RecordingRunner((0, 7, 0))

    assert launcher.setup(runner) == 7
    assert runner.commands == [
        ("uv", "sync", "--all-groups", "--locked"),
        ("pnpm", "--dir", "frontend", "install", "--frozen-lockfile"),
    ]


def test_missing_executable_has_actionable_safe_diagnostic(
    launcher: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(
        launcher.shutil, "which", lambda name: None if name == "pnpm" else "/usr/bin/tool"
    )
    monkeypatch.setenv("PIR_PROVIDER_API_KEY", "must-not-leak")

    assert launcher.setup(RecordingRunner()) == 127
    captured = capsys.readouterr()
    assert "pnpm" in captured.err
    assert "must-not-leak" not in captured.out + captured.err


def test_runner_environment_and_logs_do_not_expose_secret_values(
    launcher: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    secret_values = {
        "PIR_API_KEY": "api-value",
        "PIR_ACCESS_TOKEN": "token-value",
        "PIR_CLIENT_SECRET": "secret-value",
        "PIR_PASSWORD": "password-value",
        "PIR_CREDENTIAL": "credential-value",
    }
    for key, value in secret_values.items():
        monkeypatch.setenv(key, value)
    monkeypatch.delenv("UV_CACHE_DIR", raising=False)
    runner = RecordingRunner()

    assert launcher.setup(runner) == 0
    assert all(environment["UV_CACHE_DIR"] for environment in runner.environments)
    assert all(
        environment[key] == value
        for environment in runner.environments
        for key, value in secret_values.items()
    )
    output = capsys.readouterr().out + capsys.readouterr().err
    assert all(value not in output for value in secret_values.values())


class FakeProcess:
    def __init__(self, returncodes: Sequence[int | None]) -> None:
        self.returncodes = iter(returncodes)
        self.current: int | None = None
        self.terminated = False
        self.waited = False

    def poll(self) -> int | None:
        self.current = next(self.returncodes, self.current)
        return self.current

    def terminate(self) -> None:
        self.terminated = True
        self.current = 0

    def wait(self, timeout: float | None = None) -> int:
        del timeout
        self.waited = True
        return self.current or 0

    def kill(self) -> None:
        self.terminated = True
        self.current = -9


def test_dev_migrates_then_stops_both_children_when_one_exits(launcher: ModuleType) -> None:
    migration = RecordingRunner()
    backend = FakeProcess((None, None))
    frontend = FakeProcess((9,))
    commands: list[tuple[str, ...]] = []
    processes = iter((backend, frontend))

    def popen(command: Sequence[str], **_kwargs: Any) -> FakeProcess:
        commands.append(tuple(command))
        return next(processes)

    launcher.time.sleep = lambda _seconds: None
    assert launcher.dev(popen, runner=migration) == 9
    assert migration.commands == [("uv", "run", "alembic", "upgrade", "head")]
    assert commands == [
        (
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
        ),
        ("pnpm", "--dir", "frontend", "dev", "--host", "127.0.0.1"),
    ]
    assert backend.terminated is True


def test_main_maps_keyboard_interrupt_to_signal_exit(launcher: ModuleType) -> None:
    migration = RecordingRunner()
    backend = FakeProcess((None,))
    frontend = FakeProcess((None,))
    processes = iter((backend, frontend))

    def popen(_command: Sequence[str], **_kwargs: Any) -> FakeProcess:
        return next(processes)

    def interrupt(_seconds: float) -> None:
        raise KeyboardInterrupt

    launcher.time.sleep = interrupt
    assert launcher.dev(popen, runner=migration) == 130
    assert backend.terminated is True
    assert frontend.terminated is True


def test_dev_maps_sigterm_and_cleans_up_children(
    launcher: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    migration = RecordingRunner()
    backend = FakeProcess((None,))
    frontend = FakeProcess((None,))
    processes = iter((backend, frontend))
    handlers: dict[int, Any] = {}

    def popen(_command: Sequence[str], **_kwargs: Any) -> FakeProcess:
        return next(processes)

    def install(signum: int, handler: Any) -> Any:
        previous = handlers.get(signum, launcher.signal.SIG_DFL)
        handlers[signum] = handler
        return previous

    def terminate(_seconds: float) -> None:
        handlers[launcher.signal.SIGTERM](launcher.signal.SIGTERM, None)

    monkeypatch.setattr(launcher.signal, "signal", install)
    launcher.time.sleep = terminate

    assert launcher.dev(popen, runner=migration) == 128 + launcher.signal.SIGTERM
    assert backend.terminated is True
    assert frontend.terminated is True


def test_main_rejects_unknown_commands(
    launcher: ModuleType, capsys: pytest.CaptureFixture[str]
) -> None:
    assert launcher.main(["unknown"]) == 2
    assert "setup|dev|verify" in capsys.readouterr().err


def test_import_does_not_mutate_process_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("UV_CACHE_DIR", raising=False)
    before = dict(os.environ)
    load_launcher()
    assert dict(os.environ) == before
