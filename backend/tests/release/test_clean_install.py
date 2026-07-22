import subprocess
import sys
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path


def load_cleanup_process() -> object:
    script = Path("scripts/verify_clean_install.py")
    spec = spec_from_file_location("verify_clean_install", script)
    assert spec is not None and spec.loader is not None
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.cleanup_process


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
