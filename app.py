"""Minimal Phase 0 Streamlit entry point for TrustTrace."""

from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

# Ensure src/ is importable when launched directly via `streamlit run app.py`.
SRC_DIR = Path(__file__).resolve().parent / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from trusttrace.config import ConfigurationError, get_settings  # noqa: E402
from trusttrace.config.constants import APP_DESCRIPTION, APP_NAME  # noqa: E402


def main() -> None:
    """Render the minimal Phase 0 configuration verification shell."""
    st.set_page_config(page_title=APP_NAME, layout="wide")
    st.title(APP_NAME)
    st.caption(APP_DESCRIPTION)

    try:
        settings = get_settings()
    except ConfigurationError as exc:
        st.error(f"Configuration error: {exc}")
        st.stop()

    st.info("Phase 0 foundation initialized. Domain models, database, agent, and product pages are not yet active.")
    col1, col2, col3 = st.columns(3)
    col1.metric("Environment", settings.app_env)
    col2.metric("LLM Provider", settings.llm_provider)
    col3.metric("Max Tool Calls", settings.max_tool_calls)

    st.subheader("Validated Runtime Configuration")
    st.table(
        [
            {"Setting": "Database Path", "Value": str(settings.db_path)},
            {"Setting": "Report Directory", "Value": str(settings.report_dir)},
            {"Setting": "Bind Host", "Value": settings.host},
            {"Setting": "Max Replans", "Value": str(settings.max_replans)},
            {"Setting": "Max Tool Retries", "Value": str(settings.max_tool_retries)},
            {"Setting": "Max Concurrent Runs", "Value": str(settings.max_concurrent_runs)},
            {"Setting": "Log Level", "Value": settings.log_level},
        ]
    )


if __name__ == "__main__":
    main()
