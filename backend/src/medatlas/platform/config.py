"""Application configuration, read explicitly from environment variables.

Every setting is listed here, with its name, type, and default. There is no hidden configuration.
"""

import os
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

ENV_PREFIX = "MEDATLAS_"
ENVIRONMENTS = ("development", "test", "production")
# Which model provider the worker uses (ADR-0016). `replay` answers from recorded synthetic
# interactions and needs no key; it is the default in development and the only one CI uses.
AI_PROVIDERS = ("replay", "anthropic")
DEFAULT_REPLAY_MODEL = "recorded-model-1"
DEFAULT_ANTHROPIC_BASE_URL = "https://api.anthropic.com"
LOG_LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL")

# The repository root, so the default storage directory does not depend on the working directory.
# `.local/` is git-ignored (ADR-0011).
DEFAULT_STORAGE_DIR = Path(__file__).resolve().parents[4] / ".local" / "storage"
# backend/fixtures/ai/extraction-recordings.json, found relative to this file.
DEFAULT_RECORDINGS_FILE = (
    Path(__file__).resolve().parents[3] / "fixtures" / "ai" / "extraction-recordings.json"
)
# The replies that let the default (replay) provider also match the seeded documents' wordings to
# concepts. They are served with the default file above, and a configured file replaces both.
DEFAULT_NORMALIZATION_RECORDINGS_FILE = (
    Path(__file__).resolve().parents[3] / "fixtures" / "ai" / "normalization-recordings.json"
)


# A model identifier as providers report them (the same shape the database accepts for a model).
_MODEL_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/@+-]{0,99}")


class ConfigError(Exception):
    """Raised when the environment does not describe a valid configuration."""


@dataclass(frozen=True)
class Settings:
    database_url: str
    environment: str = "development"
    log_level: str = "INFO"
    db_pool_max_size: int = 10
    db_connect_timeout_seconds: int = 3
    storage_dir: Path = DEFAULT_STORAGE_DIR
    max_upload_bytes: int = 10 * 1024 * 1024
    # How long the raw model output and captured input of AI calls are kept, in days. None keeps
    # them until a purge is run with an explicit window (DATA-MODEL 3.15).
    ai_payload_retention_days: int | None = None
    # The model provider (ADR-0016). `ai_model` is required for `anthropic`; for `replay` it
    # defaults to the model name the checked-in recordings carry. The key is secret: it is kept
    # out of repr().
    ai_provider: str = "replay"
    ai_model: str | None = None
    ai_recordings_file: Path = DEFAULT_RECORDINGS_FILE
    anthropic_api_key: str | None = field(default=None, repr=False)
    anthropic_base_url: str = DEFAULT_ANTHROPIC_BASE_URL
    # The opt-in of a command that writes to a database by itself (platform/write_guard.py, ADR-0025
    # D14): the name of the database it may write to. Unset means the command refuses.
    confirm_write_to_database: str | None = None
    # `MEDATLAS_STORAGE_DIR` as it was written, or None if it was not set. `storage_dir` falls back
    # to the default; a command that must not use the default (the write guard) reads this.
    storage_dir_given: str | None = None

    @property
    def ai_run_model(self) -> str | None:
        """The model a new model-backed run is queued for, or None if none is configured."""
        if self.ai_model:
            return self.ai_model
        return DEFAULT_REPLAY_MODEL if self.ai_provider == "replay" else None

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> "Settings":
        """Build settings from MEDATLAS_* variables. Raises ConfigError listing every problem."""
        env = os.environ if environ is None else environ
        problems: list[str] = []

        def read(name: str, default: str | None = None) -> str | None:
            return env.get(ENV_PREFIX + name, default)

        database_url = read("DATABASE_URL") or ""
        if not database_url:
            problems.append(f"{ENV_PREFIX}DATABASE_URL is required")
        elif not database_url.startswith(("postgresql://", "postgres://")):
            problems.append(f"{ENV_PREFIX}DATABASE_URL must be a postgresql:// URL")

        environment = read("ENV", "development") or "development"
        if environment not in ENVIRONMENTS:
            problems.append(f"{ENV_PREFIX}ENV must be one of {', '.join(ENVIRONMENTS)}")

        log_level = (read("LOG_LEVEL", "INFO") or "INFO").upper()
        if log_level not in LOG_LEVELS:
            problems.append(f"{ENV_PREFIX}LOG_LEVEL must be one of {', '.join(LOG_LEVELS)}")

        def read_positive_int(name: str, default: int) -> int:
            raw = read(name)
            if raw is None:
                return default
            try:
                value = int(raw)
            except ValueError:
                value = 0
            if value < 1:
                problems.append(f"{ENV_PREFIX}{name} must be a positive integer")
                return default
            return value

        pool_max = read_positive_int("DB_POOL_MAX_SIZE", cls.db_pool_max_size)
        connect_timeout = read_positive_int(
            "DB_CONNECT_TIMEOUT_SECONDS", cls.db_connect_timeout_seconds
        )
        max_upload_bytes = read_positive_int("MAX_UPLOAD_BYTES", cls.max_upload_bytes)
        retention_days: int | None = None
        if read("AI_PAYLOAD_RETENTION_DAYS"):  # unset or empty means "keep"
            retention_days = read_positive_int("AI_PAYLOAD_RETENTION_DAYS", 1)
        storage_dir = Path(read("STORAGE_DIR") or DEFAULT_STORAGE_DIR)

        ai_provider = (read("AI_PROVIDER", "replay") or "replay").lower()
        if ai_provider not in AI_PROVIDERS:
            problems.append(f"{ENV_PREFIX}AI_PROVIDER must be one of {', '.join(AI_PROVIDERS)}")
        ai_model = read("AI_MODEL") or None
        if ai_model is not None and not _MODEL_NAME.fullmatch(ai_model):
            problems.append(f"{ENV_PREFIX}AI_MODEL must be a model name")
            ai_model = None
        anthropic_api_key = read("ANTHROPIC_API_KEY") or None

        if problems:
            raise ConfigError("; ".join(problems))
        return cls(
            database_url=database_url,
            environment=environment,
            log_level=log_level,
            db_pool_max_size=pool_max,
            db_connect_timeout_seconds=connect_timeout,
            storage_dir=storage_dir,
            max_upload_bytes=max_upload_bytes,
            ai_payload_retention_days=retention_days,
            ai_provider=ai_provider,
            ai_model=ai_model,
            ai_recordings_file=Path(read("AI_RECORDINGS_FILE") or DEFAULT_RECORDINGS_FILE),
            anthropic_api_key=anthropic_api_key,
            anthropic_base_url=read("ANTHROPIC_BASE_URL") or DEFAULT_ANTHROPIC_BASE_URL,
            confirm_write_to_database=read("CONFIRM_WRITE_TO_DATABASE") or None,
            storage_dir_given=read("STORAGE_DIR") or None,
        )
