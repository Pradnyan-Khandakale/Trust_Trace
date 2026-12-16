"""Model provider adapters and factory for TrustTrace."""

from __future__ import annotations

from trusttrace.agent.providers.base import (
    PROMPT_VERSION,
    ModelProvider,
    ProviderEvidenceSummary,
    ProviderReportNarrative,
)
from trusttrace.agent.providers.gemini import GeminiProvider
from trusttrace.agent.providers.mock import MockProvider
from trusttrace.config.settings import ConfigurationError, Settings, get_settings


def create_model_provider(settings: Settings | None = None) -> ModelProvider:
    """Instantiate the explicitly configured ModelProvider without silent fallback."""
    resolved = settings or get_settings()
    if resolved.llm_provider == "mock":
        return MockProvider()
    if resolved.llm_provider == "gemini":
        return GeminiProvider(resolved)
    raise ConfigurationError(f"Unsupported TRUSTTRACE_LLM_PROVIDER '{resolved.llm_provider}'.")


__all__ = [
    "GeminiProvider",
    "MockProvider",
    "ModelProvider",
    "PROMPT_VERSION",
    "ProviderEvidenceSummary",
    "ProviderReportNarrative",
    "create_model_provider",
]
