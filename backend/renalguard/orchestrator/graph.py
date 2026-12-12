"""LangGraph orchestrator wiring the specialist agents.

Routing is explicit: the Lab Analysis Agent always runs, the Medication Safety
Agent runs only when medications are documented, and the remaining agents run in
dependency order. A deterministic sequential fallback is provided in case
LangGraph is unavailable, so the pipeline always completes.
"""
from __future__ import annotations

from functools import lru_cache
from typing import Any

from ..agents.base import Agent, CaseContext
from ..agents.care_coordination import CareCoordinationAgent
from ..agents.clinical_safety import ClinicalSafetyAgent
from ..agents.lab_analysis import LabAnalysisAgent
from ..agents.lifestyle import LifestyleAgent
from ..agents.medication_safety import MedicationSafetyAgent
from ..agents.progression import ProgressionAgent
from ..agents.research import ResearchAgent
from .state import GraphState


def _make_node(agent: Agent):
    def node(state: GraphState) -> dict[str, Any]:
        ctx: CaseContext = state["ctx"]
        output = agent.run(ctx)
        ctx.prior[agent.name] = output
        outputs = {k: v.model_dump() for k, v in ctx.prior.items()}
        log = list(state.get("log", [])) + [agent.name]
        return {"outputs": outputs, "log": log}

    return node


def _route_medication(state: GraphState) -> str:
    ctx: CaseContext = state["ctx"]
    return "medication" if ctx.medications else "research"


@lru_cache
def get_graph():
    from langgraph.graph import END, START, StateGraph

    graph = StateGraph(GraphState)
    graph.add_node("lab", _make_node(LabAnalysisAgent()))
    graph.add_node("progression", _make_node(ProgressionAgent()))
    graph.add_node("medication", _make_node(MedicationSafetyAgent()))
    graph.add_node("research", _make_node(ResearchAgent()))
    graph.add_node("lifestyle", _make_node(LifestyleAgent()))
    graph.add_node("safety", _make_node(ClinicalSafetyAgent()))
    graph.add_node("care", _make_node(CareCoordinationAgent()))

    graph.add_edge(START, "lab")
    graph.add_edge("lab", "progression")
    graph.add_conditional_edges(
        "progression",
        _route_medication,
        {"medication": "medication", "research": "research"},
    )
    graph.add_edge("medication", "research")
    graph.add_edge("research", "lifestyle")
    graph.add_edge("lifestyle", "safety")
    graph.add_edge("safety", "care")
    graph.add_edge("care", END)
    return graph.compile()


def run_sequential(ctx: CaseContext) -> dict[str, Any]:
    """Deterministic fallback that mirrors the graph order."""
    sequence: list[Agent] = [
        LabAnalysisAgent(),
        ProgressionAgent(),
    ]
    if ctx.medications:
        sequence.append(MedicationSafetyAgent())
    sequence += [
        ResearchAgent(),
        LifestyleAgent(),
        ClinicalSafetyAgent(),
        CareCoordinationAgent(),
    ]
    log: list[str] = []
    for agent in sequence:
        output = agent.run(ctx)
        ctx.prior[agent.name] = output
        log.append(agent.name)
    return {"outputs": {k: v.model_dump() for k, v in ctx.prior.items()}, "log": log}


def run_graph(ctx: CaseContext) -> dict[str, Any]:
    try:
        compiled = get_graph()
        return compiled.invoke({"ctx": ctx, "outputs": {}, "log": []})
    except Exception:
        # Reset any partial state and use the deterministic fallback.
        ctx.prior.clear()
        return run_sequential(ctx)
