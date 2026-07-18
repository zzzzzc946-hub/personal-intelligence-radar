from hashlib import sha256
from pathlib import Path

from pir.knowledge.scanner import read_markdown, scan_source, sha256_bytes


def test_scan_source_discovers_markdown_read_only_and_deterministically(
    tmp_path: Path,
) -> None:
    root = tmp_path / "knowledge"
    (root / "02").mkdir(parents=True)
    (root / "01").mkdir()
    (root / ".hidden").mkdir()
    original_bytes = "# Topic\n\n内容".encode()
    (root / "02" / "topic.md").write_bytes(original_bytes)
    (root / "01" / "ignored.txt").write_text("ignore", encoding="utf-8")
    (root / ".hidden" / "secret.md").write_text("ignore", encoding="utf-8")

    result = scan_source(root)

    assert [item.relative_path for item in result.documents] == ["02/topic.md"]
    assert result.documents[0].content_hash == sha256_bytes(original_bytes)
    assert result.documents[0].byte_size == len(original_bytes)
    assert result.documents[0].status == "indexed"
    assert result.writes_source_files is False


def test_read_markdown_rejects_a_symlink_that_escapes_root(tmp_path: Path) -> None:
    root = tmp_path / "knowledge"
    root.mkdir()
    outside = tmp_path / "outside.md"
    outside.write_text("outside", encoding="utf-8")
    escaped = root / "escaped.md"
    escaped.symlink_to(outside)

    try:
        read_markdown(escaped, root)
    except ValueError as exc:
        assert "outside" in str(exc)
    else:
        raise AssertionError("read_markdown must reject paths outside the source root")


def test_scan_source_reports_unreadable_markdown_without_writing_source(tmp_path: Path) -> None:
    root = tmp_path / "knowledge"
    root.mkdir()
    broken_link = root / "broken.md"
    broken_link.symlink_to(root / "missing.md")

    result = scan_source(root)

    assert [(item.relative_path, item.status) for item in result.documents] == [
        ("broken.md", "unreadable")
    ]
    assert result.writes_source_files is False
    assert not broken_link.exists()


def test_sha256_bytes_matches_standard_sha256() -> None:
    content = b"stable bytes"

    assert sha256_bytes(content) == sha256(content).hexdigest()


def test_scan_source_accepts_a_single_markdown_file(tmp_path: Path) -> None:
    source_path = tmp_path / "single.markdown"
    content = b"# Single\n\ncontent"
    source_path.write_bytes(content)

    result = scan_source(source_path)

    assert len(result.documents) == 1
    assert result.documents[0].relative_path == "single.markdown"
    assert result.documents[0].content_hash == sha256_bytes(content)
    assert result.documents[0].status == "indexed"
    assert result.writes_source_files is False
