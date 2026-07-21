from pathlib import Path

from hatchling.builders.hooks.plugin.interface import BuildHookInterface

ROOT = Path(__file__).parent
EXCLUDED_PARTS = {"dist", "node_modules", "playwright-report", "test-results"}


class CustomBuildHook(BuildHookInterface):
    def initialize(self, version: str, build_data: dict[str, object]) -> None:
        del version
        force_include = build_data.setdefault("force_include", {})
        assert isinstance(force_include, dict)
        for source in (ROOT / "frontend").rglob("*"):
            relative = source.relative_to(ROOT)
            if not source.is_file() or EXCLUDED_PARTS.intersection(relative.parts):
                continue
            if source.name == ".env" or source.name.startswith(".env."):
                continue
            if source.suffix in {".db", ".sqlite"}:
                continue
            force_include[str(source)] = str(relative)
