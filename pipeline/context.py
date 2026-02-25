"""Load disease context — pipeline node 1.

Resolves the user-supplied disease name to a Hetionet node via fuzzy
matching and populates the state with the canonical identifier and
description.
"""

import logging
from typing import Optional

from agents.state import ResearchState
from pipeline.graph import find_disease_node, get_graph

logger = logging.getLogger(__name__)


def load_disease_context(state: ResearchState) -> ResearchState:
    """Resolve disease name to a knowledge graph node.

    On success, populates ``disease_node_id``, ``disease_doid``, and
    ``disease_description`` in the returned state.  On failure, appends an
    error but allows the pipeline to continue (later stages can still query
    literature even without graph paths).
    """
    disease_name = state["disease_name"]
    errors: list[str] = list(state.get("errors", []))

    graph = get_graph()
    disease_node = find_disease_node(graph, disease_name)

    if not disease_node:
        errors.append(
            f"Disease '{disease_name}' not found in knowledge graph"
        )
        logger.warning("Disease '%s' not found in knowledge graph", disease_name)
        return {**state, "errors": errors}

    node_id: str = disease_node["id"]
    doid: Optional[str] = disease_node.get("identifier")
    name: str = disease_node.get("name", disease_name)

    logger.info("Resolved '%s' -> %s (%s)", disease_name, name, doid)

    return {
        **state,
        "disease_node_id": node_id,
        "disease_description": f"{name} (knowledge graph node {doid})",
        "disease_doid": doid,
        "errors": errors,
    }
