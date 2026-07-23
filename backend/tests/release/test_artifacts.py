import tarfile
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from zipfile import ZipFile


def load_audit() -> object:
    script = Path("scripts/audit_release_artifacts.py")
    spec = spec_from_file_location("audit_release_artifacts", script)
    assert spec is not None and spec.loader is not None
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.audit


def add_text_member(archive: tarfile.TarFile, name: str, content: str) -> None:
    source = Path(archive.name).parent / "member.txt"
    source.write_text(content, encoding="utf-8")
    archive.add(source, arcname=name)


def write_valid_wheel(path: Path) -> None:
    with ZipFile(path, "w") as archive:
        archive.writestr("pir/migrations/versions/0007_intelligence_resolution.py", "")
        archive.writestr("pir/web/index.html", "")


def write_wheel_with_vite_index(path: Path, assets: dict[str, str] | None = None) -> None:
    with ZipFile(path, "w") as archive:
        archive.writestr("pir/migrations/versions/0007_intelligence_resolution.py", "")
        archive.writestr(
            "pir/web/index.html",
            """<!doctype html>
<html>
  <head>
    <link rel="modulepreload" crossorigin href="/assets/chunk-Xr2d9mKq.js">
    <script type="module" crossorigin src="/assets/index-BHh7x3mA.js"></script>
    <link rel="stylesheet" crossorigin href="/assets/index-CvQ7z9kL.css">
  </head>
  <body><div id="root"></div></body>
</html>
""",
        )
        for name, content in (assets or {}).items():
            archive.writestr(f"pir/web/{name}", content)


def write_valid_sdist(path: Path, extra: dict[str, str] | None = None) -> None:
    with tarfile.open(path, "w:gz") as archive:
        for name in (
            "pyproject.toml",
            "README.md",
            "LICENSE",
            "THIRD_PARTY_NOTICES.md",
            "backend/src/pir/migrations/versions/0007_intelligence_resolution.py",
            "frontend/pnpm-lock.yaml",
        ):
            add_text_member(archive, f"pir-0.1.1/{name}", "")
        for name, content in (extra or {}).items():
            add_text_member(archive, f"pir-0.1.1/{name}", content)


def test_audit_requires_migrations_and_web_index(tmp_path: Path) -> None:
    wheel = tmp_path / "pir-0.1.1-py3-none-any.whl"
    source = tmp_path / "pir-0.1.1.tar.gz"
    with ZipFile(wheel, "w") as archive:
        archive.writestr("pir/__init__.py", "")
    write_valid_sdist(source)

    assert load_audit()([wheel, source]) == [
        "wheel missing pir/migrations/versions/0007_intelligence_resolution.py"
    ]


def test_audit_requires_index_referenced_vite_assets_in_wheel(tmp_path: Path) -> None:
    wheel = tmp_path / "pir-0.1.1-py3-none-any.whl"
    source = tmp_path / "pir-0.1.1.tar.gz"
    write_wheel_with_vite_index(wheel, {"assets/index-BHh7x3mA.js": "console.log('ok')"})
    write_valid_sdist(source)

    assert load_audit()([wheel, source]) == [
        "wheel missing index-referenced asset pir/web/assets/chunk-Xr2d9mKq.js",
        "wheel missing index-referenced asset pir/web/assets/index-CvQ7z9kL.css",
    ]


def test_audit_requires_index_referenced_favicon_in_wheel(tmp_path: Path) -> None:
    wheel = tmp_path / "pir-0.1.1-py3-none-any.whl"
    source = tmp_path / "pir-0.1.1.tar.gz"
    with ZipFile(wheel, "w") as archive:
        archive.writestr("pir/migrations/versions/0007_intelligence_resolution.py", "")
        archive.writestr(
            "pir/web/index.html",
            '<link rel="icon" type="image/svg+xml" href="/favicon.svg">',
        )
    write_valid_sdist(source)

    assert load_audit()([wheel, source]) == [
        "wheel missing index-referenced asset pir/web/favicon.svg"
    ]


def test_audit_requires_exactly_one_wheel_and_sdist(tmp_path: Path) -> None:
    wheel = tmp_path / "pir-0.1.1-py3-none-any.whl"
    source = tmp_path / "pir-0.1.1.tar.gz"
    write_valid_wheel(wheel)
    write_valid_sdist(source)

    assert load_audit()([]) == ["release artifacts require exactly 1 wheel and 1 sdist"]
    assert load_audit()([wheel, wheel, source]) == [
        "release artifacts require exactly 1 wheel and 1 sdist"
    ]


def test_audit_rejects_private_and_generated_members(tmp_path: Path) -> None:
    wheel = tmp_path / "pir-0.1.1-py3-none-any.whl"
    source = tmp_path / "pir-0.1.1.tar.gz"
    write_valid_wheel(wheel)
    write_valid_sdist(source, {".codex/session.json": "private"})

    assert load_audit()([wheel, source]) == ["sdist contains forbidden member .codex/session.json"]


def test_audit_rejects_private_paths_in_wheel_content(tmp_path: Path) -> None:
    wheel = tmp_path / "pir-0.1.1-py3-none-any.whl"
    source = tmp_path / "pir-0.1.1.tar.gz"
    write_valid_sdist(source)
    with ZipFile(wheel, "w") as archive:
        archive.writestr("pir/migrations/versions/0007_intelligence_resolution.py", "")
        archive.writestr("pir/web/index.html", "path=/Users/private")

    assert load_audit()([wheel, source]) == ["wheel contains forbidden content pir/web/index.html"]


def test_audit_rejects_private_paths_in_sdist_content(tmp_path: Path) -> None:
    wheel = tmp_path / "pir-0.1.1-py3-none-any.whl"
    source = tmp_path / "pir-0.1.1.tar.gz"
    write_valid_wheel(wheel)
    write_valid_sdist(source, {"notes.txt": "path=/Users/private"})

    assert load_audit()([wheel, source]) == ["sdist contains forbidden content notes.txt"]
