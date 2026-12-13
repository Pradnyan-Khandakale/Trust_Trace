"""Database schema initialization, versioned migration runner, and integrity verification."""

from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path

from trusttrace.domain.exceptions import PersistenceError
from trusttrace.infrastructure.database.connection import managed_connection, transaction
from trusttrace.utils.datetime_utils import format_utc_iso, utc_now

MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"
MIGRATION_FILENAME_PATTERN = re.compile(r"^(\d+)_([a-z0-9_]+)\.sql$")


@dataclass(frozen=True)
class AppliedMigration:
    """Metadata describing an applied schema migration."""

    version: int
    name: str
    applied_at: str


def _split_sql_statements(sql_text: str) -> list[str]:
    """Split a SQL migration script into individual executable statements without comments."""
    cleaned_lines: list[str] = []
    for line in sql_text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("--"):
            continue
        cleaned_lines.append(line)
    joined = "\n".join(cleaned_lines)
    return [stmt.strip() for stmt in joined.split(";") if stmt.strip()]


def _ensure_migrations_table(conn: sqlite3.Connection) -> None:
    """Ensure the schema_migrations tracking table exists before inspecting applied versions."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            applied_at TEXT NOT NULL
        );
        """
    )


def _discover_migrations(migrations_dir: Path) -> list[tuple[int, str, Path]]:
    """Discover ordered SQL migration files sorted by numeric version."""
    if not migrations_dir.is_dir():
        raise PersistenceError(
            "Database migrations directory does not exist.",
            details={"migrations_dir": str(migrations_dir)},
        )

    discovered: list[tuple[int, str, Path]] = []
    seen_versions: set[int] = set()
    for path in sorted(migrations_dir.iterdir()):
        if not path.is_file() or path.suffix != ".sql":
            continue
        match = MIGRATION_FILENAME_PATTERN.fullmatch(path.name)
        if match is None:
            raise PersistenceError(
                f"Invalid migration filename '{path.name}'; expected NNN_name.sql."
            )
        version = int(match.group(1))
        name = match.group(2)
        if version in seen_versions:
            raise PersistenceError(f"Duplicate migration version {version} detected.")
        seen_versions.add(version)
        discovered.append((version, name, path))

    discovered.sort(key=lambda item: item[0])
    return discovered


def get_applied_migrations(conn: sqlite3.Connection) -> list[AppliedMigration]:
    """Return applied migrations in ascending version order."""
    _ensure_migrations_table(conn)
    rows = conn.execute(
        "SELECT version, name, applied_at FROM schema_migrations ORDER BY version ASC"
    ).fetchall()
    return [
        AppliedMigration(version=int(row["version"]), name=str(row["name"]), applied_at=str(row["applied_at"]))
        for row in rows
    ]


def verify_database_integrity(conn: sqlite3.Connection) -> None:
    """Run SQLite PRAGMA integrity_check and foreign_key_check on the database."""
    integrity_rows = conn.execute("PRAGMA integrity_check;").fetchall()
    messages = [str(row[0]) for row in integrity_rows]
    if messages != ["ok"]:
        raise PersistenceError(
            "SQLite integrity check failed.",
            details={"results": "; ".join(messages)},
        )

    fk_rows = conn.execute("PRAGMA foreign_key_check;").fetchall()
    if fk_rows:
        raise PersistenceError(
            "SQLite foreign key consistency check failed.",
            details={"violations": str(len(fk_rows))},
        )


def initialize_database(
    db_path: Path | str | None = None,
    *,
    migrations_dir: Path | None = None,
) -> list[AppliedMigration]:
    """Initialize SQLite schema via ordered, transactional migrations and verify integrity."""
    target_dir = migrations_dir or MIGRATIONS_DIR
    available = _discover_migrations(target_dir)

    with managed_connection(db_path) as conn:
        try:
            _ensure_migrations_table(conn)
            applied_map = {m.version: m for m in get_applied_migrations(conn)}

            if available:
                max_available = max(version for version, _, _ in available)
                unexpected_versions = [v for v in applied_map if v > max_available]
                if unexpected_versions:
                    raise PersistenceError(
                        "Database contains newer migration versions than the codebase supports; "
                        "downgrade is prohibited.",
                        details={"unexpected_versions": ",".join(map(str, unexpected_versions))},
                    )

            for version, name, sql_path in available:
                existing = applied_map.get(version)
                if existing is not None:
                    if existing.name != name:
                        raise PersistenceError(
                            f"Migration version {version} mismatch: database has '{existing.name}', "
                            f"file has '{name}'."
                        )
                    continue

                statements = _split_sql_statements(sql_path.read_text(encoding="utf-8"))
                with transaction(conn):
                    for stmt in statements:
                        conn.execute(stmt)
                    conn.execute(
                        "INSERT INTO schema_migrations (version, name, applied_at) VALUES (?, ?, ?)",
                        (version, name, format_utc_iso(utc_now())),
                    )

            verify_database_integrity(conn)
            return get_applied_migrations(conn)
        except PersistenceError:
            raise
        except sqlite3.Error as exc:
            raise PersistenceError(
                "Database initialization failed.",
                details={"sqlite_error": type(exc).__name__},
            ) from exc
