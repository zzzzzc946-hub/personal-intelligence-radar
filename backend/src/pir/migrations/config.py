def require_database_url(database_url: str | None) -> str:
    """Return the configured Alembic URL or raise a stable configuration error."""
    if database_url is None:
        raise RuntimeError("Alembic sqlalchemy.url is required")
    return database_url
