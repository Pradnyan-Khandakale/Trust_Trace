"""Shared internal pagination, JSON, and error-translation helpers for repositories."""

from __future__ import annotations

import math
import sqlite3
from dataclasses import dataclass
from typing import Generic, TypeVar

from trusttrace.domain.exceptions import DomainValidationError, PersistenceError

T = TypeVar("T")

DEFAULT_PAGE = 1
DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100


@dataclass(frozen=True)
class Page(Generic[T]):
    """Typed paginated query result returned by repository list operations."""

    items: list[T]
    page: int
    page_size: int
    total_items: int
    total_pages: int


def validate_pagination(page: int, page_size: int) -> tuple[int, int, int]:
    """Validate page and page_size bounds and return (page, page_size, offset)."""
    if page < 1:
        raise DomainValidationError("page must be a positive integer (>= 1).", details={"field": "page"})
    if page_size < 1 or page_size > MAX_PAGE_SIZE:
        raise DomainValidationError(
            f"page_size must be between 1 and {MAX_PAGE_SIZE}.",
            details={"field": "page_size"},
        )
    offset = (page - 1) * page_size
    return page, page_size, offset


def build_page(items: list[T], page: int, page_size: int, total_items: int) -> Page[T]:
    """Construct a Page container from items and total count."""
    total_pages = math.ceil(total_items / page_size) if total_items > 0 else 0
    return Page(
        items=items,
        page=page,
        page_size=page_size,
        total_items=total_items,
        total_pages=total_pages,
    )


def validate_sort(
    sort_by: str,
    sort_order: str,
    allowed_columns: dict[str, str],
) -> tuple[str, str]:
    """Validate sort column and direction against an explicit allowlist."""
    if sort_by not in allowed_columns:
        raise DomainValidationError(
            f"Unsupported sort field '{sort_by}'.",
            details={"field": "sort_by"},
        )
    normalized_order = sort_order.strip().upper()
    if normalized_order not in {"ASC", "DESC"}:
        raise DomainValidationError(
            f"Unsupported sort order '{sort_order}'. Must be ASC or DESC.",
            details={"field": "sort_order"},
        )
    return allowed_columns[sort_by], normalized_order


def translate_sqlite_error(exc: sqlite3.Error, context: str) -> PersistenceError:
    """Translate a sqlite3 exception into a safe PersistenceError without leaking SQL."""
    return PersistenceError(
        f"{context}: database persistence constraint or operation failed.",
        retryable=isinstance(exc, sqlite3.OperationalError),
        details={"sqlite_error": type(exc).__name__},
    )
