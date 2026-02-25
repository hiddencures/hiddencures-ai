"""Research pipeline state definition.

The ResearchState TypedDict is the single data structure that flows through
every node in the LangGraph pipeline. Each node receives state and returns
a new dict with ``{**state, "new_field": value}`` — state is never mutated
in place.
"""

from typing import Optional, TypedDict


class ResearchState(TypedDict):
    """Immutable state object passed between all pipeline nodes."""

    # Input
    disease_name: str
    run_id: str

    # After load_context
    disease_node_id: Optional[str]
    disease_description: Optional[str]
    disease_doid: Optional[str]

    # After detect_signals
    candidates: Optional[list[dict]]

    # After gather_evidence
    evidence_bundles: Optional[list[dict]]

    # After reason
    hypotheses: Optional[list[dict]]
    reasoning_chains: Optional[list[str]]

    # After score_and_store
    published_ids: Optional[list[str]]

    # Configuration
    use_cache: bool

    # Metadata
    errors: list[str]
    started_at: str
    completed_at: Optional[str]
