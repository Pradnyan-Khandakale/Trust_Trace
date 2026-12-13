# TrustTrace

**Auditable Enterprise AI Investigation Agent** (Research Prototype)

> **Status:** Phase 0 — Project Foundation & Configuration complete. Domain models, database persistence, deterministic business services, LangGraph workflow, evaluation harness, and full product UI are scheduled in subsequent phases.

TrustTrace is an evidence-grounded enterprise AI investigation prototype designed around bounded execution, deterministic policy evaluation, persistent task state, human approval for consequential writes, and repeatable evaluation. It is a local research prototype operating on synthetic data and is **not** production-ready software.

---

## Authoritative Specifications

All specifications live under `docs/`:

- [PRD.md](docs/PRD.md) — Product scope, functional requirements, and acceptance criteria
- [ARCHITECTURE.md](docs/ARCHITECTURE.md) — Modular monolith architecture and approved stack
- [DATABASE.md](docs/DATABASE.md) — SQLite schema, constraints, and persistence rules
- [API.md](docs/API.md) — Internal service contracts, authorization matrix, and configuration
- [DESIGN.md](docs/DESIGN.md) — Visual design system and UI rules
- [AGENTS.md](docs/AGENTS.md) — Mandatory engineering standards

Implementation sequence: [Prompts/Implementation.md](Prompts/Implementation.md)

---

## Prerequisites

- **Python:** CPython `3.13.14` (or compatible Python `3.11+` verified against `requirements.txt`)
- **Git:** Optional for local version tracking

---

## Local Setup

1. **Create and activate the virtual environment (Windows PowerShell):**

   ```powershell
   & "C:\Users\91932\AppData\Roaming\uv\python\cpython-3.13.14-windows-x86_64-none\python.exe" -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

2. **Install pinned dependencies:**

   ```powershell
   python -m pip install -r requirements.txt
   ```

3. **Configure environment variables (optional in default `mock` mode):**

   ```powershell
   Copy-Item .env.example .env
   ```

   Edit `.env` only if you want to customize paths, limits, or enable Gemini mode (`TRUSTTRACE_LLM_PROVIDER=gemini`, `GEMINI_API_KEY`, `GEMINI_MODEL`). Never commit `.env` or API keys.

---

## Running Tests

```powershell
.\.venv\Scripts\python.exe -m pytest
```

---

## Launching the Initial Streamlit App

By default, TrustTrace runs in deterministic `mock` mode and does not require a `GEMINI_API_KEY`.

```powershell
.\.venv\Scripts\streamlit.exe run app.py --server.address 127.0.0.1
```
