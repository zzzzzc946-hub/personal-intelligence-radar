from pir.core.settings import Settings


def test_settings_default_to_local_only_and_sqlite() -> None:
    settings = Settings(_env_file=None)

    assert settings.app_host == "127.0.0.1"
    assert settings.app_port == 8765
    assert settings.database_url == "sqlite:///./data/pir.db"
    assert settings.log_level == "INFO"


def test_settings_read_pir_prefixed_environment(monkeypatch) -> None:
    monkeypatch.setenv("PIR_APP_PORT", "9001")
    monkeypatch.setenv("PIR_DATABASE_URL", "sqlite:///./data/test.db")

    settings = Settings(_env_file=None)

    assert settings.app_port == 9001
    assert settings.database_url == "sqlite:///./data/test.db"
