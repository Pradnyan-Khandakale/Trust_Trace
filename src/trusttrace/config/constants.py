"""Canonical configuration defaults and allowed values for TrustTrace."""

APP_NAME = "TrustTrace"
APP_DESCRIPTION = "Auditable Enterprise AI Investigation Agent"

SUPPORTED_APP_ENVS: tuple[str, ...] = ("development", "test", "local")
SUPPORTED_LLM_PROVIDERS: tuple[str, ...] = ("mock", "gemini")
SUPPORTED_LOG_LEVELS: tuple[str, ...] = ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL")

DEFAULT_APP_ENV = "development"
DEFAULT_DB_PATH = "data/trusttrace.db"
DEFAULT_LLM_PROVIDER = "mock"

DEFAULT_MAX_TOOL_CALLS = 6
DEFAULT_MAX_REPLANS = 1
DEFAULT_MAX_TOOL_RETRIES = 1
DEFAULT_MAX_CONCURRENT_RUNS = 1

DEFAULT_LOG_LEVEL = "INFO"
DEFAULT_REPORT_DIR = "reports/evaluations"
DEFAULT_HOST = "127.0.0.1"
