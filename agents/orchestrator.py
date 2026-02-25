"""LangGraph pipeline orchestrator.

Defines the five-node stateful workflow:
  load_context → detect_signals → gather_evidence → reason → score_and_store
"""

from langgraph.graph import END, StateGraph

from agents.state import ResearchState
from pipeline.context import load_disease_context
from pipeline.evidence import gather_evidence
from pipeline.reasoning import reason_and_hypothesize
from pipeline.scoring import score_and_store
from pipeline.signal import detect_signals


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
