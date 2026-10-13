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


def test_the_model_provider_defaults_to_replay_with_the_recorded_model() -> None:
    settings = Settings.from_env(VALID)
    assert settings.ai_provider == "replay"
    assert settings.ai_run_model == "recorded-model-1"
    assert settings.anthropic_api_key is None
    assert settings.ai_recordings_file.name == "extraction-recordings.json"


def test_anthropic_needs_a_model_to_queue_a_run_and_never_prints_its_key() -> None:
    settings = Settings.from_env(
        {
            **VALID,
            "MEDATLAS_AI_PROVIDER": "Anthropic",
            "MEDATLAS_ANTHROPIC_API_KEY": "sk-ant-SENTINEL-KEY",
        }
    )
    assert settings.ai_provider == "anthropic"
    assert settings.ai_run_model is None  # no default: the owner chooses (and pays for) a model
    assert "SENTINEL-KEY" not in repr(settings)
    named = Settings.from_env(
        {**VALID, "MEDATLAS_AI_PROVIDER": "anthropic", "MEDATLAS_AI_MODEL": "claude-opus-5-5"}
    )
    assert named.ai_run_model == "claude-opus-5-5"


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("MEDATLAS_AI_PROVIDER", "openai"),
        ("MEDATLAS_AI_PROVIDER", ""),
        ("MEDATLAS_AI_MODEL", "has space"),
        ("MEDATLAS_AI_MODEL", "x" * 101),
    ],
)
def test_an_unknown_provider_or_a_malformed_model_is_reported(name: str, value: str) -> None:
    if value == "":  # an empty provider means "not set": the default applies
        assert Settings.from_env({**VALID, name: value}).ai_provider == "replay"
        return
    with pytest.raises(ConfigError, match=name):
        Settings.from_env({**VALID, name: value})
