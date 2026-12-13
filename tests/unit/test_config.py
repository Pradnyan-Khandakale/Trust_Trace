"""Unit tests for TrustTrace Phase 0 centralized configuration."""

from __future__ import annotations

from pathlib import Path

import pytest

from trusttrace.config import ConfigurationError, clear_settings_cache, get_settings, load_settings


def test_defaults_load_in_mock_mode_without_api_key(tmp_path: Path) -> None:
    """Default configuration loads cleanly in mock mode without GEMINI_API_KEY."""
    settings = load_settings(env={}, env_file=tmp_path / "missing.env")

    assert settings.app_env == "development"
    assert settings.db_path == Path("data/trusttrace.db")
    assert settings.llm_provider == "mock"
    assert settings.gemini_api_key is None
    assert settings.gemini_model is None
    assert settings.max_tool_calls == 6
    assert settings.max_replans == 1
    assert settings.max_tool_retries == 1
    assert settings.max_concurrent_runs == 1
    assert settings.log_level == "INFO"
    assert settings.report_dir == Path("reports/evaluations")
    assert settings.host == "127.0.0.1"


def test_env_file_loading_and_process_env_precedence(tmp_path: Path) -> None:
    """Process environment values override .env file values."""
    env_file = tmp_path / ".env"
    env_file.write_text(
        "\n".join(
            [
                "# Comment line",
                "APP_ENV=test",
                "TRUSTTRACE_MAX_TOOL_CALLS=4",
                'TRUSTTRACE_LOG_LEVEL="debug"',
            ]
        ),
        encoding="utf-8",
    )

    settings = load_settings(
        env={"TRUSTTRACE_MAX_TOOL_CALLS": "5"},
        env_file=env_file,
    )

    assert settings.app_env == "test"
    assert settings.max_tool_calls == 5
    assert settings.log_level == "DEBUG"


def test_gemini_mode_requires_api_key_and_model(tmp_path: Path) -> None:
    """Gemini mode fails clearly when GEMINI_API_KEY or GEMINI_MODEL is missing."""
    missing_env = tmp_path / "missing.env"

    with pytest.raises(ConfigurationError, match="GEMINI_API_KEY"):
        load_settings(
            env={"TRUSTTRACE_LLM_PROVIDER": "gemini", "GEMINI_MODEL": "gemini-2.5-flash"},
            env_file=missing_env,
        )

    with pytest.raises(ConfigurationError, match="GEMINI_MODEL"):
        load_settings(
            env={"TRUSTTRACE_LLM_PROVIDER": "gemini", "GEMINI_API_KEY": "test-placeholder-key"},
            env_file=missing_env,
        )


def test_gemini_mode_succeeds_and_masks_secret_in_repr(tmp_path: Path) -> None:
    """Gemini mode accepts valid key and model while masking the secret in repr/str."""
    secret_value = "test-placeholder-not-a-real-key"
    settings = load_settings(
        env={
            "TRUSTTRACE_LLM_PROVIDER": "GEMINI",
            "GEMINI_API_KEY": secret_value,
            "GEMINI_MODEL": "gemini-2.5-flash",
        },
        env_file=tmp_path / "missing.env",
    )

    assert settings.llm_provider == "gemini"
    assert settings.gemini_model == "gemini-2.5-flash"
    assert settings.gemini_api_key is not None
    assert settings.gemini_api_key.get_secret_value() == secret_value
    assert secret_value not in repr(settings)
    assert secret_value not in str(settings)


@pytest.mark.parametrize(
    ("env_overrides", "expected_fragment"),
    [
        ({"TRUSTTRACE_LLM_PROVIDER": "openai"}, "Unsupported TRUSTTRACE_LLM_PROVIDER"),
        ({"APP_ENV": "invalid_env"}, "Unsupported APP_ENV"),
        ({"TRUSTTRACE_LOG_LEVEL": "TRACE"}, "Unsupported TRUSTTRACE_LOG_LEVEL"),
        ({"TRUSTTRACE_DB_PATH": "   "}, "TRUSTTRACE_DB_PATH"),
        ({"TRUSTTRACE_DB_PATH": "data/"}, "not a directory"),
        ({"TRUSTTRACE_REPORT_DIR": ""}, "TRUSTTRACE_REPORT_DIR"),
        ({"TRUSTTRACE_HOST": "  "}, "TRUSTTRACE_HOST"),
        ({"TRUSTTRACE_MAX_TOOL_CALLS": "abc"}, "must be a valid integer"),
        ({"TRUSTTRACE_MAX_TOOL_CALLS": "0"}, "TRUSTTRACE_MAX_TOOL_CALLS must be at least 1"),
        ({"TRUSTTRACE_MAX_REPLANS": "-1"}, "TRUSTTRACE_MAX_REPLANS cannot be negative"),
        ({"TRUSTTRACE_MAX_TOOL_RETRIES": "-1"}, "TRUSTTRACE_MAX_TOOL_RETRIES cannot be negative"),
        ({"TRUSTTRACE_MAX_CONCURRENT_RUNS": "0"}, "TRUSTTRACE_MAX_CONCURRENT_RUNS must be at least 1"),
    ],
)
def test_invalid_configuration_raises_clear_error(
    tmp_path: Path,
    env_overrides: dict[str, str],
    expected_fragment: str,
) -> None:
    """Invalid configuration fails fast with an actionable ConfigurationError."""
    with pytest.raises(ConfigurationError, match=expected_fragment):
        load_settings(env=env_overrides, env_file=tmp_path / "missing.env")


def test_malformed_env_file_raises_configuration_error(tmp_path: Path) -> None:
    """Malformed lines in .env fail clearly instead of being ignored."""
    bad_env = tmp_path / ".env"
    bad_env.write_text("NOT_A_KEY_VALUE_LINE\n", encoding="utf-8")

    with pytest.raises(ConfigurationError, match="expected KEY=VALUE"):
        load_settings(env={}, env_file=bad_env)


def test_get_settings_caches_until_cleared(monkeypatch: pytest.MonkeyPatch) -> None:
    """get_settings caches validated settings and respects clear_settings_cache."""
    clear_settings_cache()
    monkeypatch.setenv("TRUSTTRACE_LLM_PROVIDER", "mock")
    monkeypatch.setenv("TRUSTTRACE_MAX_TOOL_CALLS", "6")
    first = get_settings()

    monkeypatch.setenv("TRUSTTRACE_MAX_TOOL_CALLS", "3")
    second = get_settings()
    assert first is second
    assert second.max_tool_calls == 6

    clear_settings_cache()
    third = get_settings()
    assert third.max_tool_calls == 3
    clear_settings_cache()
