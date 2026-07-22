import json
import tomllib
from pathlib import Path

from pir import __version__
from pir.core.settings import Settings
from pir.main import create_app

RELEASE_VERSION = "0.1.1"


def test_release_version_is_consistent_across_distribution_and_api_surfaces() -> None:
    pyproject = tomllib.loads(Path("pyproject.toml").read_text(encoding="utf-8"))
    lockfile = tomllib.loads(Path("uv.lock").read_text(encoding="utf-8"))
    frontend_package = json.loads(Path("frontend/package.json").read_text(encoding="utf-8"))
    frontend_openapi = json.loads(Path("frontend/openapi.json").read_text(encoding="utf-8"))
    locked_project = next(
        package
        for package in lockfile["package"]
        if package["name"] == pyproject["project"]["name"]
    )

    versions = {
        "pyproject": pyproject["project"]["version"],
        "uv.lock": locked_project["version"],
        "pir.__version__": __version__,
        "FastAPI": create_app(Settings(_env_file=None)).version,
        "frontend package": frontend_package["version"],
        "frontend OpenAPI": frontend_openapi["info"]["version"],
    }

    assert versions == {surface: RELEASE_VERSION for surface in versions}


def test_changelog_has_dated_v0_1_1_release_section() -> None:
    changelog = Path("CHANGELOG.md").read_text(encoding="utf-8")

    assert "## [Unreleased]\n\n## [0.1.1] - 2026-07-23" in changelog
