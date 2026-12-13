"""Stable identifier generation utilities."""

from __future__ import annotations

import uuid


def generate_uuid() -> str:
    """Return a new canonical UUID4 string."""
    return str(uuid.uuid4())
