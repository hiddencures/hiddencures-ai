"""LangGraph pipeline orchestrator.

Defines the five-node stateful workflow.  Nodes 3-5 (evidence, reasoning,
scoring) are stubbed as pass-through functions until their layers are
implemented.
"""

import logging

from langgraph.graph import END, StateGraph

from agents.state import ResearchState
from pipeline.context import load_disease_context
from pipeline.signal import detect_signals

logger = logging.getLogger(__name__)


# ── Stub nodes (pass-through until implemented) ─────────────────────────

def gather_evidence(state: ResearchState) -> ResearchState:
    """Placeholder — evidence gathering not yet implemented."""
    logger.info("[stub] gather_evidence: not yet implemented, passing through")
    return {**state, "evidence_bundles": []}


def reason_and_hypothesize(state: ResearchState) -> ResearchState:
    """Placeholder — LLM reasoning not yet implemented."""
    logger.info("[stub] reason_and_hypothesize: not yet implemented, passing through")
    return {**state, "hypotheses": [], "reasoning_chains": []}


def score_and_store(state: ResearchState) -> ResearchState:
    """Placeholder — scoring / storage not yet implemented."""
    logger.info("[stub] score_and_store: not yet implemented, passing through")
    return {**state, "published_ids": []}


# ── Pipeline builder ────────────────────────────────────────────────────

def build_pipeline() -> object:
    """Construct and compile the LangGraph research pipeline."""
    graph = StateGraph(ResearchState)

    graph.add_node("load_context", load_disease_context)
    graph.add_node("detect_signals", detect_signals)
    graph.add_node("gather_evidence", gather_evidence)
    graph.add_node("reason", reason_and_hypothesize)
    graph.add_node("score_and_store", score_and_store)

    graph.set_entry_point("load_context")
    graph.add_edge("load_context", "detect_signals")
    graph.add_edge("detect_signals", "gather_evidence")
    graph.add_edge("gather_evidence", "reason")
    graph.add_edge("reason", "score_and_store")
    graph.add_edge("score_and_store", END)

    return graph.compile()
