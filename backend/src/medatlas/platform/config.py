"""Application configuration, read explicitly from environment variables.

Every setting is listed here, with its name, type, and default. There is no hidden configuration.
"""

import os
from collections.abc import Mapping
from dataclasses import dataclass

ENV_PREFIX = "MEDATLAS_"
ENVIRONMENTS = ("development", "test", "production")
LOG_LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL")


class ConfigError(Exception):
    """Raised when the environment does not describe a valid configuration."""


@dataclass(frozen=True)
class Settings:
    database_url: str
    environment: str = "development"
    log_level: str = "INFO"
    db_pool_max_size: int = 10
    db_connect_timeout_seconds: int = 3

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

        if problems:
            raise ConfigError("; ".join(problems))
        return cls(
            database_url=database_url,
            environment=environment,
            log_level=log_level,
            db_pool_max_size=pool_max,
            db_connect_timeout_seconds=connect_timeout,
        )
