"""LLM provider interface."""
from __future__ import annotations

from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class LLMProvider(Protocol):
    name: str

    def write_summary(self, *, task: str, context: dict[str, Any], fallback: str) -> str:
        """Return a human-readable summary. Must fall back to ``fallback`` on failure."""
        ...
