from pathlib import Path

from sqlalchemy import text

from pir.db.session import build_engine


def test_sqlite_engine_enables_required_pragmas(tmp_path: Path) -> None:
    engine = build_engine(f"sqlite:///{tmp_path / 'pir.db'}")

    with engine.connect() as connection:
        foreign_keys = connection.execute(text("PRAGMA foreign_keys")).scalar_one()
        journal_mode = connection.execute(text("PRAGMA journal_mode")).scalar_one()
        synchronous = connection.execute(text("PRAGMA synchronous")).scalar_one()
        busy_timeout = connection.execute(text("PRAGMA busy_timeout")).scalar_one()

    assert foreign_keys == 1
    assert str(journal_mode).lower() == "wal"
    assert synchronous == 1
    assert busy_timeout == 5000
