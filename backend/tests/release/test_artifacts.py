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


def test_audit_requires_migrations_and_web_index(tmp_path: Path) -> None:
    wheel = tmp_path / "pir-0.1.0-py3-none-any.whl"
    with ZipFile(wheel, "w") as archive:
        archive.writestr("pir/__init__.py", "")

    assert load_audit()([wheel]) == [
        "wheel missing pir/migrations/versions/0007_intelligence_resolution.py"
    ]


def test_audit_rejects_private_and_generated_members(tmp_path: Path) -> None:
    source = tmp_path / "pir-0.1.0.tar.gz"
    with tarfile.open(source, "w:gz") as archive:
        add_text_member(archive, ".codex/session.json", "private")

    assert load_audit()([source]) == ["sdist contains forbidden member .codex/session.json"]
