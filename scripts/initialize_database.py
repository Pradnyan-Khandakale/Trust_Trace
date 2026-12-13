"""Initialize the TrustTrace SQLite database schema safely without deleting existing data."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from trusttrace.config import get_settings  # noqa: E402
from trusttrace.infrastructure.database.initialize import initialize_database  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    """Run database initialization and report applied migrations."""
    parser = argparse.ArgumentParser(description="Initialize TrustTrace SQLite database schema.")
    parser.add_argument(
        "--db-path",
        type=Path,
        default=None,
        help="Optional SQLite database file path (defaults to TRUSTTRACE_DB_PATH).",
    )
    args = parser.parse_args(argv)

    target_path = args.db_path or get_settings().db_path
    applied = initialize_database(target_path)
    print(f"Database initialized at '{target_path}'. Applied migrations: {len(applied)}")
    for migration in applied:
        print(f"  - v{migration.version:03d}: {migration.name} ({migration.applied_at})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
