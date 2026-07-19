import hashlib
import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy.engine import make_url


@dataclass(frozen=True)
class BackupResult:
    destination: Path
    checksum_sha256: str
    revision: str
    table_counts: dict[str, int]
    size_bytes: int
    created_at: datetime


def _database_path(database_url: str) -> Path:
    url = make_url(database_url)
    if url.get_backend_name() != "sqlite":
        raise ValueError("backup_database supports only SQLite URLs")
    database = url.database
    if database is None or database in ("", ":memory:"):
        raise ValueError("a file-backed SQLite database is required")
    return Path(database).expanduser().resolve()


def _open_read_only(path: Path) -> sqlite3.Connection:
    connection = sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True)
    connection.execute("PRAGMA query_only=ON")
    return connection


def _snapshot_identity(connection: sqlite3.Connection) -> tuple[str, dict[str, int]]:
    quick_check = connection.execute("PRAGMA quick_check").fetchone()
    if quick_check != ("ok",):
        raise RuntimeError(f"SQLite quick_check failed: {quick_check!r}")
    revision_row = connection.execute("SELECT version_num FROM alembic_version").fetchone()
    if revision_row is None or not isinstance(revision_row[0], str):
        raise RuntimeError("backup does not contain an Alembic revision")
    table_counts = {
        table_name: int(connection.execute(f'SELECT COUNT(*) FROM "{table_name}"').fetchone()[0])
        for table_name in ("workspaces", "jobs")
    }
    return revision_row[0], table_counts


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as artifact:
        for chunk in iter(lambda: artifact.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def backup_database(source_url: str, destination: Path) -> BackupResult:
    source_path = _database_path(source_url)
    resolved_destination = destination.expanduser().resolve()
    if source_path == resolved_destination:
        raise ValueError("backup destination must differ from source database")
    if resolved_destination.exists():
        raise FileExistsError(f"backup destination already exists: {resolved_destination.name}")
    resolved_destination.parent.mkdir(parents=True, exist_ok=True)

    source = _open_read_only(source_path)
    destination_connection: sqlite3.Connection | None = None
    try:
        expected_revision, expected_counts = _snapshot_identity(source)
        destination_connection = sqlite3.connect(resolved_destination)
        source.backup(destination_connection)
        destination_connection.commit()
    except Exception:
        if destination_connection is not None:
            destination_connection.close()
        resolved_destination.unlink(missing_ok=True)
        raise
    else:
        destination_connection.close()
    finally:
        source.close()

    checksum = _sha256(resolved_destination)
    verification = _open_read_only(resolved_destination)
    try:
        revision, table_counts = _snapshot_identity(verification)
    finally:
        verification.close()
    if revision != expected_revision or table_counts != expected_counts:
        resolved_destination.unlink(missing_ok=True)
        raise RuntimeError("backup verification did not match source snapshot")
    if _sha256(resolved_destination) != checksum:
        resolved_destination.unlink(missing_ok=True)
        raise RuntimeError("backup checksum changed during verification")

    return BackupResult(
        destination=resolved_destination,
        checksum_sha256=checksum,
        revision=revision,
        table_counts=table_counts,
        size_bytes=resolved_destination.stat().st_size,
        created_at=datetime.now(UTC),
    )
