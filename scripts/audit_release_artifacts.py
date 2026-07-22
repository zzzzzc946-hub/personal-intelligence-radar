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
PRIVATE_PATH_PREFIX = "/" + "Users/"
PRIVATE_PATH_PREFIX_BYTES = b"/" + b"Users/"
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
        or name.startswith(PRIVATE_PATH_PREFIX)
    )


def content_members_with_private_paths(artifact: Path) -> list[str]:
    if artifact.suffix == ".whl":
        with ZipFile(artifact) as archive:
            return [
                member.filename.rstrip("/")
                for member in archive.infolist()
                if not member.is_dir() and PRIVATE_PATH_PREFIX_BYTES in archive.read(member)
            ]

    with tarfile.open(artifact) as archive:
        members = [member for member in archive.getmembers() if member.isfile()]
        names = [member.name.rstrip("/") for member in members]
        prefix = names[0].split("/", 1)[0] if names and "/" in names[0] else ""
        if prefix.startswith("."):
            prefix = ""
        return [
            member.name.rstrip("/").removeprefix(f"{prefix}/")
            for member in members
            if PRIVATE_PATH_PREFIX_BYTES in (archive.extractfile(member) or b"").read()
        ]


def audit(artifacts: Iterable[Path]) -> list[str]:
    artifact_list = list(artifacts)
    wheels = [artifact for artifact in artifact_list if artifact.suffix == ".whl"]
    sources = [artifact for artifact in artifact_list if artifact.name.endswith(".tar.gz")]
    if len(wheels) != 1 or len(sources) != 1:
        return ["release artifacts require exactly 1 wheel and 1 sdist"]

    errors: list[str] = []
    for artifact in sorted(artifact_list):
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
        errors.extend(
            f"{kind} contains forbidden content {name}"
            for name in content_members_with_private_paths(artifact)
        )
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
