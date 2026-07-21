from pathlib import Path

from alembic import command
from alembic.config import Config


def build_alembic_config(database_url: str) -> Config:
    """Return Alembic configuration rooted in installed package resources."""
    config = Config(str(Path(__file__).with_name("migrations") / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", database_url)
    return config


def upgrade_database(database_url: str) -> None:
    """Upgrade a database to the fixed release migration head."""
    command.upgrade(build_alembic_config(database_url), "0007_intelligence_resolution")
