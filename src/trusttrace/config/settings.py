"""Centralized environment configuration and validation for TrustTrace."""

from __future__ import annotations

import os
from collections.abc import Mapping
from functools import lru_cache
from pathlib import Path

from pydantic import BaseModel, ConfigDict, SecretStr, ValidationError, field_validator, model_validator

from trusttrace.config.constants import (
    DEFAULT_APP_ENV,
    DEFAULT_DB_PATH,
    DEFAULT_HOST,
    DEFAULT_LLM_PROVIDER,
    DEFAULT_LOG_LEVEL,
    DEFAULT_MAX_CONCURRENT_RUNS,
    DEFAULT_MAX_REPLANS,
    DEFAULT_MAX_TOOL_CALLS,
    DEFAULT_MAX_TOOL_RETRIES,
    DEFAULT_REPORT_DIR,
    SUPPORTED_APP_ENVS,
    SUPPORTED_LLM_PROVIDERS,
    SUPPORTED_LOG_LEVELS,
)


class ConfigurationError(ValueError):
    """Raised when application configuration is missing, malformed, or unsupported."""


def _parse_env_file(env_path: Path) -> dict[str, str]:
    """Parse simple KEY=VALUE lines from a .env file without external dependencies."""
    if not env_path.is_file():
        return {}

    parsed: dict[str, str] = {}
    for line_no, raw_line in enumerate(env_path.read_text(encoding="utf-8").splitlines(), start=1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export ") :].strip()
        if "=" not in line:
            raise ConfigurationError(
                f"Invalid line {line_no} in environment file '{env_path}': expected KEY=VALUE."
            )
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if not key:
            raise ConfigurationError(
                f"Invalid line {line_no} in environment file '{env_path}': empty variable name."
            )
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        parsed[key] = value
    return parsed


def _parse_int(raw_value: str | int, env_name: str) -> int:
    """Parse an integer configuration value and raise a clear ConfigurationError on failure."""
    if isinstance(raw_value, bool):
        raise ConfigurationError(f"{env_name} must be an integer, got boolean.")
    if isinstance(raw_value, int):
        return raw_value
    stripped = raw_value.strip()
    if not stripped:
        raise ConfigurationError(f"{env_name} must be an integer, got an empty value.")
    try:
        return int(stripped)
    except ValueError as exc:
        raise ConfigurationError(
            f"{env_name} must be a valid integer, got '{raw_value}'."
        ) from exc


def _normalize_optional_str(value: str | None) -> str | None:
    """Strip whitespace and convert empty strings to None."""
    if value is None:
        return None
    stripped = value.strip()
    return stripped if stripped else None


class Settings(BaseModel):
    """Validated runtime settings for TrustTrace."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    app_env: str = DEFAULT_APP_ENV
    db_path: Path = Path(DEFAULT_DB_PATH)
    llm_provider: str = DEFAULT_LLM_PROVIDER
    gemini_api_key: SecretStr | None = None
    gemini_model: str | None = None
    max_tool_calls: int = DEFAULT_MAX_TOOL_CALLS
    max_replans: int = DEFAULT_MAX_REPLANS
    max_tool_retries: int = DEFAULT_MAX_TOOL_RETRIES
    max_concurrent_runs: int = DEFAULT_MAX_CONCURRENT_RUNS
    log_level: str = DEFAULT_LOG_LEVEL
    report_dir: Path = Path(DEFAULT_REPORT_DIR)
    host: str = DEFAULT_HOST

    @field_validator("app_env", mode="before")
    @classmethod
    def _validate_app_env(cls, value: object) -> str:
        if not isinstance(value, str) or not value.strip():
            raise ValueError(
                f"APP_ENV must be one of {', '.join(SUPPORTED_APP_ENVS)}."
            )
        normalized = value.strip().lower()
        if normalized not in SUPPORTED_APP_ENVS:
            raise ValueError(
                f"Unsupported APP_ENV '{value}'. Supported values: {', '.join(SUPPORTED_APP_ENVS)}."
            )
        return normalized

    @field_validator("db_path", mode="before")
    @classmethod
    def _validate_db_path(cls, value: object) -> Path:
        if isinstance(value, Path):
            raw_str = str(value).strip()
        elif isinstance(value, str):
            raw_str = value.strip()
        else:
            raise ValueError("TRUSTTRACE_DB_PATH must be a non-empty file path.")

        if not raw_str or raw_str == ".":
            raise ValueError("TRUSTTRACE_DB_PATH must be a non-empty file path.")
        if raw_str.endswith(("/", "\\")):
            raise ValueError(
                f"TRUSTTRACE_DB_PATH must point to a database file, not a directory ('{raw_str}')."
            )
        path = Path(raw_str)
        if path.exists() and path.is_dir():
            raise ValueError(
                f"TRUSTTRACE_DB_PATH points to an existing directory ('{raw_str}')."
            )
        return path

    @field_validator("report_dir", mode="before")
    @classmethod
    def _validate_report_dir(cls, value: object) -> Path:
        if isinstance(value, Path):
            raw_str = str(value).strip()
        elif isinstance(value, str):
            raw_str = value.strip()
        else:
            raise ValueError("TRUSTTRACE_REPORT_DIR must be a non-empty directory path.")

        if not raw_str:
            raise ValueError("TRUSTTRACE_REPORT_DIR must be a non-empty directory path.")
        path = Path(raw_str)
        if path.exists() and path.is_file():
            raise ValueError(
                f"TRUSTTRACE_REPORT_DIR points to an existing file ('{raw_str}')."
            )
        return path

    @field_validator("llm_provider", mode="before")
    @classmethod
    def _validate_llm_provider(cls, value: object) -> str:
        if not isinstance(value, str) or not value.strip():
            raise ValueError(
                f"TRUSTTRACE_LLM_PROVIDER must be one of {', '.join(SUPPORTED_LLM_PROVIDERS)}."
            )
        normalized = value.strip().lower()
        if normalized not in SUPPORTED_LLM_PROVIDERS:
            raise ValueError(
                f"Unsupported TRUSTTRACE_LLM_PROVIDER '{value}'. "
                f"Supported providers: {', '.join(SUPPORTED_LLM_PROVIDERS)}."
            )
        return normalized

    @field_validator("log_level", mode="before")
    @classmethod
    def _validate_log_level(cls, value: object) -> str:
        if not isinstance(value, str) or not value.strip():
            raise ValueError(
                f"TRUSTTRACE_LOG_LEVEL must be one of {', '.join(SUPPORTED_LOG_LEVELS)}."
            )
        normalized = value.strip().upper()
        if normalized not in SUPPORTED_LOG_LEVELS:
            raise ValueError(
                f"Unsupported TRUSTTRACE_LOG_LEVEL '{value}'. "
                f"Supported levels: {', '.join(SUPPORTED_LOG_LEVELS)}."
            )
        return normalized

    @field_validator("host", mode="before")
    @classmethod
    def _validate_host(cls, value: object) -> str:
        if not isinstance(value, str) or not value.strip():
            raise ValueError("TRUSTTRACE_HOST must be a non-empty bind address.")
        return value.strip()

    @field_validator("max_tool_calls")
    @classmethod
    def _validate_max_tool_calls(cls, value: int) -> int:
        if value < 1:
            raise ValueError("TRUSTTRACE_MAX_TOOL_CALLS must be at least 1.")
        return value

    @field_validator("max_replans")
    @classmethod
    def _validate_max_replans(cls, value: int) -> int:
        if value < 0:
            raise ValueError("TRUSTTRACE_MAX_REPLANS cannot be negative.")
        return value

    @field_validator("max_tool_retries")
    @classmethod
    def _validate_max_tool_retries(cls, value: int) -> int:
        if value < 0:
            raise ValueError("TRUSTTRACE_MAX_TOOL_RETRIES cannot be negative.")
        return value

    @field_validator("max_concurrent_runs")
    @classmethod
    def _validate_max_concurrent_runs(cls, value: int) -> int:
        if value < 1:
            raise ValueError("TRUSTTRACE_MAX_CONCURRENT_RUNS must be at least 1.")
        return value

    @model_validator(mode="after")
    def _validate_provider_requirements(self) -> Settings:
        # Gemini mode requires explicit credentials and model name; mock mode needs neither.
        if self.llm_provider == "gemini":
            if self.gemini_api_key is None or not self.gemini_api_key.get_secret_value().strip():
                raise ValueError(
                    "GEMINI_API_KEY is required when TRUSTTRACE_LLM_PROVIDER is set to 'gemini'. "
                    "Set GEMINI_API_KEY or switch TRUSTTRACE_LLM_PROVIDER to 'mock'."
                )
            if not self.gemini_model:
                raise ValueError(
                    "GEMINI_MODEL must be explicitly configured when TRUSTTRACE_LLM_PROVIDER is 'gemini'."
                )
        return self


def load_settings(
    env: Mapping[str, str] | None = None,
    env_file: Path | str | None = ".env",
) -> Settings:
    """Load and validate application settings from environment variables and an optional .env file."""
    merged_env: dict[str, str] = {}
    if env_file is not None:
        merged_env.update(_parse_env_file(Path(env_file)))

    source_env = os.environ if env is None else env
    merged_env.update({k: v for k, v in source_env.items()})

    raw_api_key = _normalize_optional_str(merged_env.get("GEMINI_API_KEY"))
    raw_model = _normalize_optional_str(merged_env.get("GEMINI_MODEL"))

    try:
        return Settings(
            app_env=merged_env.get("APP_ENV", DEFAULT_APP_ENV),
            db_path=merged_env.get("TRUSTTRACE_DB_PATH", DEFAULT_DB_PATH),
            llm_provider=merged_env.get("TRUSTTRACE_LLM_PROVIDER", DEFAULT_LLM_PROVIDER),
            gemini_api_key=SecretStr(raw_api_key) if raw_api_key is not None else None,
            gemini_model=raw_model,
            max_tool_calls=_parse_int(
                merged_env.get("TRUSTTRACE_MAX_TOOL_CALLS", DEFAULT_MAX_TOOL_CALLS),
                "TRUSTTRACE_MAX_TOOL_CALLS",
            ),
            max_replans=_parse_int(
                merged_env.get("TRUSTTRACE_MAX_REPLANS", DEFAULT_MAX_REPLANS),
                "TRUSTTRACE_MAX_REPLANS",
            ),
            max_tool_retries=_parse_int(
                merged_env.get("TRUSTTRACE_MAX_TOOL_RETRIES", DEFAULT_MAX_TOOL_RETRIES),
                "TRUSTTRACE_MAX_TOOL_RETRIES",
            ),
            max_concurrent_runs=_parse_int(
                merged_env.get("TRUSTTRACE_MAX_CONCURRENT_RUNS", DEFAULT_MAX_CONCURRENT_RUNS),
                "TRUSTTRACE_MAX_CONCURRENT_RUNS",
            ),
            log_level=merged_env.get("TRUSTTRACE_LOG_LEVEL", DEFAULT_LOG_LEVEL),
            report_dir=merged_env.get("TRUSTTRACE_REPORT_DIR", DEFAULT_REPORT_DIR),
            host=merged_env.get("TRUSTTRACE_HOST", DEFAULT_HOST),
        )
    except ConfigurationError:
        raise
    except ValidationError as exc:
        messages = "; ".join(err["msg"] for err in exc.errors())
        raise ConfigurationError(f"Invalid TrustTrace configuration: {messages}") from exc


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached validated Settings loaded from the process environment."""
    return load_settings()


def clear_settings_cache() -> None:
    """Clear the cached Settings instance (primarily for tests)."""
    get_settings.cache_clear()
