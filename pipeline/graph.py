"""Hetionet knowledge graph loader and disease-node lookup.

Loads the Hetionet v1.0 JSON file into a NetworkX graph, caches it as a
module-level singleton so subsequent calls are instant, and provides fuzzy
disease-name matching via ``find_disease_node()``.
"""

import json
import logging
import os
from typing import Optional

import networkx as nx
from rapidfuzz import fuzz, process

logger = logging.getLogger(__name__)

_GRAPH_CACHE: Optional[nx.Graph] = None

HETIONET_PATH = os.getenv(
    "HETIONET_PATH", os.path.join("data", "hetionet", "hetionet-v1.0.json")
)


def get_graph() -> nx.Graph:
    """Return the Hetionet graph, loading from disk on first call.

    The graph is cached as a module-level singleton so repeated calls within
    the same process are free.
    """
    global _GRAPH_CACHE  # noqa: PLW0603
    if _GRAPH_CACHE is not None:
        return _GRAPH_CACHE

    _GRAPH_CACHE = _load_hetionet(HETIONET_PATH)
    return _GRAPH_CACHE


def _load_hetionet(path: str) -> nx.Graph:
    """Parse the Hetionet JSON file and build a NetworkX graph."""
    logger.info("Loading Hetionet from %s …", path)

    with open(path, "r") as fh:
        data = json.load(fh)

    graph = nx.Graph()

    for node in data["nodes"]:
        graph.add_node(
            node["identifier"],
            kind=node["kind"],
            name=node["name"],
            identifier=node["identifier"],
            **{k: v for k, v in node.get("data", {}).items()},
        )

    for edge in data["edges"]:
        graph.add_edge(
            edge["source_id"][1],
            edge["target_id"][1],
            kind=edge["kind"],
            direction=edge["direction"],
            **{k: v for k, v in edge.get("data", {}).items()},
        )

    logger.info(
        "Hetionet loaded: %d nodes, %d edges",
        graph.number_of_nodes(),
        graph.number_of_edges(),
    )
    return graph


def _best_disease_match(
    disease_name: str, name_list: list[str], score_cutoff: int
) -> Optional[tuple[str, float]]:
    """Try multiple fuzzy scorers and return the best (name, score) or None.

    Uses WRatio first (good for reordered tokens), then falls back to
    token_set_ratio (good for substring/superset queries like
    "glioblastoma" → "malignant glioma").
    """
    best: Optional[tuple[str, float]] = None

    for scorer in (fuzz.WRatio, fuzz.token_set_ratio, fuzz.partial_ratio):
        result = process.extractOne(
            disease_name, name_list, scorer=scorer, score_cutoff=score_cutoff
        )
        if result and (best is None or result[1] > best[1]):
            best = (result[0], result[1])

    return best


def find_disease_node(
    graph: nx.Graph, disease_name: str, score_cutoff: int = 50
) -> Optional[dict]:
    """Fuzzy-match *disease_name* against all Disease nodes in the graph.

    Returns a dict with the matching node's attributes (including ``id``),
    or ``None`` if no match exceeds *score_cutoff*.
    """
    disease_nodes = [
        (node, data)
        for node, data in graph.nodes(data=True)
        if data.get("kind") == "Disease"
    ]

    if not disease_nodes:
        return None

    names = [(node, data["name"]) for node, data in disease_nodes]
    name_list = [n[1] for n in names]

    best = _best_disease_match(disease_name, name_list, score_cutoff)
    if best:
        matched_name, _score = best
        idx = next(i for i, n in enumerate(names) if n[1] == matched_name)
        node_id = names[idx][0]
        return {"id": node_id, **graph.nodes[node_id]}

    return None


def search_disease_nodes(
    graph: nx.Graph, query: str, limit: int = 20
) -> list[tuple[str, str, float]]:
    """Return up to *limit* Disease nodes matching *query*, ranked by score.

    Each result is a ``(node_id, name, score)`` tuple.  Uses the maximum
    score across multiple fuzzy scorers for each candidate.
    """
    disease_nodes = [
        (node, data)
        for node, data in graph.nodes(data=True)
        if data.get("kind") == "Disease"
    ]

    names = {data["name"]: node for node, data in disease_nodes}
    name_list = list(names.keys())

    scored: dict[str, float] = {}
    for scorer in (fuzz.WRatio, fuzz.token_set_ratio, fuzz.partial_ratio):
        for name, score, _idx in process.extract(
            query, name_list, scorer=scorer, limit=limit
        ):
            scored[name] = max(scored.get(name, 0.0), score)

    ranked = sorted(scored.items(), key=lambda x: x[1], reverse=True)[:limit]
    return [(names[name], name, score) for name, score in ranked]
