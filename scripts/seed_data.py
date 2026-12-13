"""Seed synthetic enterprise records into the TrustTrace SQLite database."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from trusttrace.config import get_settings  # noqa: E402
from trusttrace.infrastructure.database.seed import DEFAULT_SYNTHETIC_DIR, seed_synthetic_data  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    """Validate synthetic CSV records and seed SQLite idempotently."""
    parser = argparse.ArgumentParser(description="Seed TrustTrace synthetic enterprise datasets.")
    parser.add_argument(
        "--db-path",
        type=Path,
        default=None,
        help="Optional SQLite database file path (defaults to TRUSTTRACE_DB_PATH).",
    )
    parser.add_argument(
        "--synthetic-dir",
        type=Path,
        default=DEFAULT_SYNTHETIC_DIR,
        help="Directory containing vendors.csv, purchase_orders.csv, invoices.csv, and policies.csv.",
    )
    parser.add_argument(
        "--update-existing",
        action="store_true",
        help="Opt-in to update existing enterprise seed rows (requires --confirm).",
    )
    parser.add_argument(
        "--confirm",
        action="store_true",
        help="Explicitly confirm overwriting existing seed records when --update-existing is set.",
    )
    args = parser.parse_args(argv)

    target_db = args.db_path or get_settings().db_path
    summary = seed_synthetic_data(
        db_path=target_db,
        synthetic_dir=args.synthetic_dir,
        update_existing=args.update_existing,
        confirm_update=args.confirm,
    )
    print(f"Seeded synthetic datasets into '{target_db}' (update_existing={summary.update_existing}):")
    for name, report in [
        ("vendors", summary.vendors),
        ("purchase_orders", summary.purchase_orders),
        ("invoices", summary.invoices),
        ("policies", summary.policies),
    ]:
        print(
            f"  - {name}: loaded={report.loaded}, affected={report.affected}, skipped={report.skipped}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
