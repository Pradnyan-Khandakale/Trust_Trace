"""SQLite connection factory and explicit transaction management (DATABASE.md §2.1, §18)."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from trusttrace.config import get_settings
from trusttrace.domain.exceptions import PersistenceError


def _resolve_db_path(db_path: Path | str | None) -> str:
    """Resolve the SQLite database path from explicit argument or validated settings."""
    if db_path is None:
        return str(get_settings().db_path)
    return str(db_path)


def get_connection(db_path: Path | str | None = None) -> sqlite3.Connection:
    """Open a configured SQLite connection with foreign keys, busy timeout, and WAL mode."""
    target = _resolve_db_path(db_path)
    is_memory = target == ":memory:" or target.startswith("file::memory:")

    try:
        if not is_memory:
            Path(target).parent.mkdir(parents=True, exist_ok=True)

        conn = sqlite3.connect(target, timeout=5.0, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA busy_timeout = 5000;")
        if not is_memory:
            conn.execute("PRAGMA journal_mode = WAL;")
        return conn
    except sqlite3.Error as exc:
        raise PersistenceError(
            "Failed to open SQLite database connection.",
            retryable=True,
            details={"sqlite_error": type(exc).__name__},
        ) from exc


@contextmanager
def managed_connection(db_path: Path | str | None = None) -> Iterator[sqlite3.Connection]:
    """Context manager that opens and closes an application SQLite connection."""
    conn = get_connection(db_path)
    try:
        yield conn
    finally:
        conn.close()


@contextmanager
def transaction(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    """Execute database operations within an explicit SQLite transaction."""
    started_here = not conn.in_transaction
    if started_here:
        try:
            conn.execute("BEGIN")
        except sqlite3.Error as exc:
            raise PersistenceError(
                "Failed to begin database transaction.",
                retryable=True,
                details={"sqlite_error": type(exc).__name__},
            ) from exc

    try:
        yield conn
    except Exception:
        if started_here and conn.in_transaction:
            conn.rollback()
        raise
    else:
        if started_here and conn.in_transaction:
            try:
                conn.commit()
            except sqlite3.Error as exc:
                conn.rollback()
                raise PersistenceError(
                    "Failed to commit database transaction.",
                    retryable=True,
                    details={"sqlite_error": type(exc).__name__},
                ) from exc
