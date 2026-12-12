"""Shared graph state for the orchestrator."""
from __future__ import annotations

from typing import Any, TypedDict

from ..agents.base import CaseContext


class GraphState(TypedDict, total=False):
    ctx: CaseContext
    outputs: dict[str, dict[str, Any]]
    log: list[str]
