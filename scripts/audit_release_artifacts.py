import argparse
import tarfile
from collections.abc import Iterable
from pathlib import Path
from zipfile import ZipFile

FORBIDDEN_PARTS = {
    ".codex",
    ".worktrees",
    ".pnpm-store",
    "graphify-out",
    "node_modules",
    "playwright-report",
    "test-results",
}
FORBIDDEN_NAMES = {".env", "coverage", ".coverage", "htmlcov"}
WHEEL_REQUIRED = (
    "pir/migrations/versions/0007_intelligence_resolution.py",
    "pir/web/index.html",
)
SDIST_REQUIRED = (
    "pyproject.toml",
    "README.md",
    "LICENSE",
    "THIRD_PARTY_NOTICES.md",
    "backend/src/pir/migrations/versions/0007_intelligence_resolution.py",
    "frontend/pnpm-lock.yaml",
)


def normalized_members(artifact: Path) -> list[str]:
    if artifact.suffix == ".whl":
        with ZipFile(artifact) as archive:
            return [name.rstrip("/") for name in archive.namelist()]

    with tarfile.open(artifact) as archive:
        names = [member.name.rstrip("/") for member in archive.getmembers()]
    prefix = names[0].split("/", 1)[0] if names and "/" in names[0] else ""
    if prefix.startswith("."):
        prefix = ""
    return [name.removeprefix(f"{prefix}/") for name in names] if prefix else names


def forbidden_member(name: str) -> bool:
    parts = Path(name).parts
    return (
        any(part in FORBIDDEN_PARTS or part in FORBIDDEN_NAMES for part in parts)
        or any(part.startswith(".env.") for part in parts)
        or any(part.endswith(".db") for part in parts)
        or name.endswith(".sqlite")
        or name.startswith("/Users/")
    )


def audit(artifacts: Iterable[Path]) -> list[str]:
    errors: list[str] = []
    for artifact in sorted(artifacts):
        kind = "wheel" if artifact.suffix == ".whl" else "sdist"
        members = normalized_members(artifact)
        forbidden = [name for name in members if forbidden_member(name)]
        if forbidden:
            errors.extend(f"{kind} contains forbidden member {name}" for name in forbidden)
            continue
        required = WHEEL_REQUIRED if kind == "wheel" else SDIST_REQUIRED
        missing = next((name for name in required if name not in members), None)
        if missing is not None:
            errors.append(f"{kind} missing {missing}")
            continue
    return errors


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dist-dir", type=Path, required=True)
    args = parser.parse_args()
    artifacts = [*args.dist_dir.glob("*.whl"), *args.dist_dir.glob("*.tar.gz")]
    errors = audit(artifacts)
    if errors:
        print("\n".join(errors))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
