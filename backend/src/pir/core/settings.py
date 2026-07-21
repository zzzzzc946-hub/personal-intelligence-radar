from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="PIR_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_host: str = "127.0.0.1"
    app_port: int = Field(default=8765, ge=1, le=65535)
    database_url: str = "sqlite:///./data/pir.db"
    data_dir: Path = Path("./data")
    log_level: str = "INFO"


@lru_cache
def get_settings() -> Settings:
    return Settings()
