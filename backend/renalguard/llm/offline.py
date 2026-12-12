"""Deterministic offline provider.

Returns the structured fallback text produced by the agents. This keeps the
whole pipeline reproducible and free of external network calls.
"""
from __future__ import annotations

from typing import Any


class OfflineProvider:
    name = "offline"

    def write_summary(self, *, task: str, context: dict[str, Any], fallback: str) -> str:
        return fallback
