import subprocess
import sys
from pathlib import Path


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
