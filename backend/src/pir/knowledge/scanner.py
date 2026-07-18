import os
from dataclasses import dataclass
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path

MARKDOWN_SUFFIXES = frozenset({".md", ".markdown"})


@dataclass(frozen=True, slots=True)
class ScannedDocument:
    relative_path: str
    absolute_path: Path
    content_hash: str | None
    byte_size: int
    modified_at: datetime
    status: str
    content: bytes | None = None


@dataclass(frozen=True, slots=True)
class ScanResult:
    documents: list[ScannedDocument]
    writes_source_files: bool = False


def sha256_bytes(content: bytes) -> str:
    return sha256(content).hexdigest()


def read_markdown(path: Path, root: Path) -> bytes:
    resolved_root = root.resolve()
    resolved_path = path.resolve(strict=True)
    try:
        resolved_path.relative_to(resolved_root)
    except ValueError as exc:
        raise ValueError(f"path is outside source root: {path}") from exc

    if resolved_path.suffix.lower() not in MARKDOWN_SUFFIXES:
        raise ValueError(f"path is not a Markdown file: {path}")
    return resolved_path.read_bytes()


def _unreadable_document(path: Path, root: Path) -> ScannedDocument:
    try:
        relative_path = path.relative_to(root).as_posix()
    except ValueError:
        relative_path = path.name
    try:
        stat_result = path.lstat()
    except OSError:
        return ScannedDocument(
            relative_path=relative_path,
            absolute_path=path,
            content_hash=None,
            byte_size=0,
            modified_at=datetime.now(UTC),
            status="unreadable",
        )
    return ScannedDocument(
        relative_path=relative_path,
        absolute_path=path,
        content_hash=None,
        byte_size=stat_result.st_size,
        modified_at=datetime.fromtimestamp(stat_result.st_mtime, UTC),
        status="unreadable",
    )


def scan_source(root: Path) -> ScanResult:
    resolved_root = root.resolve(strict=True)
    if resolved_root.is_file():
        if resolved_root.suffix.lower() not in MARKDOWN_SUFFIXES:
            raise ValueError(f"source file is not Markdown: {resolved_root}")
        content = read_markdown(resolved_root, resolved_root)
        stat_result = resolved_root.stat()
        return ScanResult(
            documents=[
                ScannedDocument(
                    relative_path=resolved_root.name,
                    absolute_path=resolved_root,
                    content_hash=sha256_bytes(content),
                    byte_size=len(content),
                    modified_at=datetime.fromtimestamp(stat_result.st_mtime, UTC),
                    status="indexed",
                    content=content,
                )
            ]
        )
    if not resolved_root.is_dir():
        raise NotADirectoryError(resolved_root)

    documents: list[ScannedDocument] = []
    for current_root, directory_names, file_names in os.walk(
        resolved_root,
        followlinks=False,
    ):
        directory_names[:] = sorted(
            directory_name
            for directory_name in directory_names
            if not directory_name.startswith(".")
        )
        for file_name in sorted(file_names):
            path = Path(current_root) / file_name
            if path.suffix.lower() not in MARKDOWN_SUFFIXES:
                continue

            try:
                content = read_markdown(path, resolved_root)
            except ValueError:
                continue
            except OSError:
                documents.append(_unreadable_document(path, resolved_root))
                continue

            stat_result = path.stat()
            relative_path = path.relative_to(resolved_root).as_posix()
            documents.append(
                ScannedDocument(
                    relative_path=relative_path,
                    absolute_path=path,
                    content_hash=sha256_bytes(content),
                    byte_size=len(content),
                    modified_at=datetime.fromtimestamp(stat_result.st_mtime, UTC),
                    status="indexed",
                    content=content,
                )
            )

    documents.sort(key=lambda document: document.relative_path)
    return ScanResult(documents=documents)
