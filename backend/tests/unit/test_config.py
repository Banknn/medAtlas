from pathlib import Path

import pytest

from medatlas.platform.config import DEFAULT_STORAGE_DIR, ConfigError, Settings

VALID = {"MEDATLAS_DATABASE_URL": "postgresql://u:p@localhost:5432/db"}


def test_defaults_apply_when_only_database_url_is_set() -> None:
    settings = Settings.from_env(VALID)
    assert settings.environment == "development"
    assert settings.log_level == "INFO"
    assert settings.db_pool_max_size == 10


def test_explicit_values_are_read() -> None:
    settings = Settings.from_env(
        {
            **VALID,
            "MEDATLAS_ENV": "test",
            "MEDATLAS_LOG_LEVEL": "debug",
            "MEDATLAS_DB_POOL_MAX_SIZE": "3",
        }
    )
    assert (settings.environment, settings.log_level, settings.db_pool_max_size) == (
        "test",
        "DEBUG",
        3,
    )


def test_storage_and_upload_settings_have_defaults_and_can_be_set() -> None:
    defaults = Settings.from_env(VALID)
    assert defaults.max_upload_bytes == 10 * 1024 * 1024
    assert defaults.storage_dir == DEFAULT_STORAGE_DIR
    assert DEFAULT_STORAGE_DIR.name == "storage"
    assert DEFAULT_STORAGE_DIR.parent.name == ".local"

    custom = Settings.from_env(
        {**VALID, "MEDATLAS_STORAGE_DIR": "/data/blobs", "MEDATLAS_MAX_UPLOAD_BYTES": "2048"}
    )
    assert custom.storage_dir == Path("/data/blobs")
    assert custom.max_upload_bytes == 2048


def test_an_invalid_upload_limit_is_reported() -> None:
    with pytest.raises(ConfigError, match="MEDATLAS_MAX_UPLOAD_BYTES"):
        Settings.from_env({**VALID, "MEDATLAS_MAX_UPLOAD_BYTES": "lots"})


def test_missing_database_url_is_an_error() -> None:
    with pytest.raises(ConfigError, match="MEDATLAS_DATABASE_URL is required"):
        Settings.from_env({})


def test_all_problems_are_reported_together() -> None:
    with pytest.raises(ConfigError) as error:
        Settings.from_env(
            {
                "MEDATLAS_DATABASE_URL": "mysql://nope",
                "MEDATLAS_ENV": "staging",
                "MEDATLAS_DB_POOL_MAX_SIZE": "0",
            }
        )
    message = str(error.value)
    assert "postgresql:// URL" in message
    assert "MEDATLAS_ENV" in message
    assert "MEDATLAS_DB_POOL_MAX_SIZE" in message


def test_error_message_does_not_echo_the_database_url_credentials() -> None:
    with pytest.raises(ConfigError) as error:
        Settings.from_env({"MEDATLAS_DATABASE_URL": "mysql://user:hunter2@host/db"})
    assert "hunter2" not in str(error.value)


def test_the_ai_payload_retention_window_is_unset_by_default_and_can_be_set() -> None:
    assert Settings.from_env(VALID).ai_payload_retention_days is None
    assert (
        Settings.from_env(
            {**VALID, "MEDATLAS_AI_PAYLOAD_RETENTION_DAYS": ""}
        ).ai_payload_retention_days
        is None
    )
    assert (
        Settings.from_env(
            {**VALID, "MEDATLAS_AI_PAYLOAD_RETENTION_DAYS": "30"}
        ).ai_payload_retention_days
        == 30
    )


@pytest.mark.parametrize("value", ["0", "-3", "soon", "1.5"])
def test_an_invalid_retention_window_is_reported(value: str) -> None:
    with pytest.raises(ConfigError, match="MEDATLAS_AI_PAYLOAD_RETENTION_DAYS"):
        Settings.from_env({**VALID, "MEDATLAS_AI_PAYLOAD_RETENTION_DAYS": value})
