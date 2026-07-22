import subprocess
from pathlib import Path

from hatchling.builders.hooks.plugin.interface import BuildHookInterface

ROOT = Path(__file__).parent


class CustomBuildHook(BuildHookInterface):
    def initialize(self, version: str, build_data: dict[str, object]) -> None:
        del version
        subprocess.run(("pnpm", "--dir", "frontend", "install", "--frozen-lockfile"), check=True)
        subprocess.run(("pnpm", "--dir", "frontend", "build"), check=True)
        force_include = build_data.setdefault("force_include", {})
        assert isinstance(force_include, dict)
        force_include[str(ROOT / "frontend" / "dist")] = "pir/web"
