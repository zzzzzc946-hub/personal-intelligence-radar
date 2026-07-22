import subprocess
from html.parser import HTMLParser
from pathlib import Path

from hatchling.builders.hooks.plugin.interface import BuildHookInterface

ROOT = Path(__file__).parent


class AssetReferenceParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.paths: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        if tag == "script" and attributes.get("type") == "module":
            self._add(attributes.get("src"))
        link_rels = set((attributes.get("rel") or "").split())
        if tag == "link" and link_rels.intersection({"stylesheet", "modulepreload"}):
            self._add(attributes.get("href"))

    def _add(self, value: str | None) -> None:
        if value is not None and value.startswith("/assets/"):
            self.paths.append(value.removeprefix("/"))


def index_asset_paths(index_html: str) -> list[str]:
    parser = AssetReferenceParser()
    parser.feed(index_html)
    return parser.paths


class CustomBuildHook(BuildHookInterface):
    def initialize(self, version: str, build_data: dict[str, object]) -> None:
        del version
        subprocess.run(("pnpm", "--dir", "frontend", "install", "--frozen-lockfile"), check=True)
        subprocess.run(("pnpm", "--dir", "frontend", "build"), check=True)
        dist = ROOT / "frontend" / "dist"
        index = dist / "index.html"
        asset_paths = index_asset_paths(index.read_text(encoding="utf-8"))
        if not asset_paths:
            raise RuntimeError("frontend build did not produce index-referenced assets")
        missing_assets = [
            asset_path for asset_path in asset_paths if not (dist / asset_path).is_file()
        ]
        if missing_assets:
            raise RuntimeError(f"frontend build missing assets: {', '.join(missing_assets)}")
        force_include = build_data.setdefault("force_include", {})
        assert isinstance(force_include, dict)
        for source in dist.rglob("*"):
            if source.is_file():
                force_include[str(source)] = str(Path("pir/web") / source.relative_to(dist))
