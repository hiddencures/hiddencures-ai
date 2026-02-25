"""Signal detection layer — knowledge graph path analysis.

Given a disease node, identify drugs with unexplored mechanistic connections
by finding and scoring paths through the Hetionet knowledge graph.

**Performance strategy:** rather than calling ``all_simple_paths`` once per
drug (extremely slow on a 2M-edge graph), we expand outward from the disease
node level-by-level.  When expansion reaches a Compound node the path is
recorded; non-compound nodes are expanded further up to ``MAX_PATH_HOPS``.
This traverses the graph once and completes in seconds for cutoff ≤ 3.

The scoring heuristic rewards:
- Mechanistically informative edge types (binds, associates > causes, presents)
- Shorter paths (length decay)
- Diverse path types (paths through different biological mechanisms)
"""

import logging
import os
from collections import defaultdict

import networkx as nx

from agents.state import ResearchState
from pipeline.graph import get_graph

logger = logging.getLogger(__name__)

MAX_PATH_HOPS = int(os.getenv("MAX_PATH_HOPS", "3"))
MAX_PATHS_PER_DRUG = int(os.getenv("MAX_PATHS_PER_DRUG", "50"))
TOP_K = int(os.getenv("TOP_K_CANDIDATES", "10"))

# Edge-type weights — higher means stronger repurposing signal.
# Mapped to Hetionet's single-word edge kinds.
PATH_TYPE_WEIGHTS: dict[str, float] = {
    "binds": 1.0,
    "upregulates": 0.9,
    "downregulates": 0.9,
    "associates": 0.85,
    "participates": 0.8,
    "regulates": 0.6,
    "interacts": 0.6,
    "resembles": 0.5,
    "covaries": 0.5,
    "expresses": 0.4,
    "includes": 0.4,
    "presents": 0.3,
    "localizes": 0.3,
    "causes": 0.3,
    "treats": 0.0,
    "palliates": 0.0,
}


def get_indicated_drugs(graph: nx.Graph, disease_node: str) -> set:
    """Return the set of drugs already indicated or palliating *disease_node*.

    These are excluded from candidate generation because they represent
    known (not novel) drug-disease relationships.
    """
    excluded: set = set()
    for neighbor in graph.neighbors(disease_node):
        edge_data = graph.edges[disease_node, neighbor]
        if edge_data.get("kind") in ("treats", "palliates"):
            if graph.nodes[neighbor].get("kind") == "Compound":
                excluded.add(neighbor)
    return excluded


def _discover_paths(
    graph: nx.Graph,
    disease_node: str,
    cutoff: int,
    max_per_drug: int,
    excluded: set,
) -> dict[str, list[list]]:
    """Expand outward from *disease_node*, collecting simple paths that
    terminate at a Compound node.

    Uses explicit nested iteration (no DFS stack / frozenset overhead).
    Paths are stored in Drug → … → Disease order.
    """
    drug_paths: dict[str, list[list]] = defaultdict(list)

    def _record(drug: str, path: list) -> None:
        if drug not in excluded and len(drug_paths[drug]) < max_per_drug:
            drug_paths[drug].append(path)

    nodes = graph.nodes
    d = disease_node

    # ── 1-hop: Compound directly adjacent to disease ────────────────
    for n1 in graph.neighbors(d):
        if nodes[n1].get("kind") == "Compound":
            _record(n1, [n1, d])
            continue

        if cutoff < 2:
            continue

        # ── 2-hop: Drug → n1 → Disease ─────────────────────────────
        for n2 in graph.neighbors(n1):
            if n2 == d:
                continue
            if nodes[n2].get("kind") == "Compound":
                _record(n2, [n2, n1, d])
                continue

            if cutoff < 3:
                continue

            # ── 3-hop: Drug → n2 → n1 → Disease ────────────────────
            for n3 in graph.neighbors(n2):
                if n3 == d or n3 == n1:
                    continue
                if nodes[n3].get("kind") == "Compound":
                    _record(n3, [n3, n2, n1, d])
                    continue

                if cutoff < 4:
                    continue

                # ── 4-hop: Drug → n3 → n2 → n1 → Disease ──────────
                for n4 in graph.neighbors(n3):
                    if n4 == d or n4 == n1 or n4 == n2:
                        continue
                    if nodes[n4].get("kind") == "Compound":
                        _record(n4, [n4, n3, n2, n1, d])

    return dict(drug_paths)


def score_drug_paths(graph: nx.Graph, paths: list[list]) -> float:
    """Score a drug based on the quality and diversity of its paths to the disease.

    Each path's score is the product of its edge weights multiplied by a
    length-decay factor (``1 / hop_count``).  Previously-unseen edge-type
    combinations receive a 1.2× diversity bonus.
    """
    if not paths:
        return 0.0

    total_score = 0.0
    seen_path_types: set[tuple[str, ...]] = set()

    for path in paths:
        path_score = 1.0
        path_type_key: list[str] = []

        for i in range(len(path) - 1):
            edge_data = graph.edges[path[i], path[i + 1]]
            edge_type = edge_data.get("kind", "unknown")
            weight = PATH_TYPE_WEIGHTS.get(edge_type, 0.3)
            path_score *= weight
            path_type_key.append(edge_type)

        # Length decay — shorter paths score higher
        path_score *= 1 / len(path)

        # Diversity bonus — new edge-type combinations score higher
        type_key = tuple(path_type_key)
        if type_key not in seen_path_types:
            path_score *= 1.2
            seen_path_types.add(type_key)

        total_score += path_score

    return total_score


def path_to_readable(graph: nx.Graph, path: list) -> str:
    """Convert a node path to a human-readable string with edge types.

    Example output::

        Metformin (Compound) --[binds]--> PRKAB1 (Gene) --[associates]--> …
    """
    parts: list[str] = []
    for i, node in enumerate(path):
        node_data = graph.nodes[node]
        parts.append(f"{node_data.get('name', node)} ({node_data.get('kind', '?')})")
        if i < len(path) - 1:
            edge_data = graph.edges[path[i], path[i + 1]]
            parts.append(f"--[{edge_data.get('kind', '?')}]-->")
    return " ".join(parts)


def detect_signals(state: ResearchState) -> ResearchState:
    """Find drugs with unexplored connections to the disease via graph paths.

    Expands outward from the disease node to discover all simple paths
    (up to ``MAX_PATH_HOPS`` edges) that terminate at Compound nodes.
    Each compound is scored and the top-K are returned.

    Results are cached to disk (keyed by disease, hops, and paths-per-drug)
    so repeat runs for the same disease return instantly.  Pass
    ``use_cache=False`` in state to force a fresh computation.
    """
    from pipeline.cache import load_path_cache, save_path_cache

    if not state.get("disease_node_id"):
        return {**state, "candidates": []}

    disease_node = state["disease_node_id"]
    disease_name = state.get("disease_name", "")
    top_k = int(os.getenv("TOP_K_CANDIDATES", str(TOP_K)))
    use_cache = state.get("use_cache", True)

    # ── Cache check ──────────────────────────────────────────────────
    if use_cache:
        cached = load_path_cache(disease_node, MAX_PATH_HOPS, MAX_PATHS_PER_DRUG)
        if cached is not None:
            logger.info(
                "Cache HIT: %s (%s) — %d candidates loaded",
                disease_name, disease_node, len(cached),
            )
            selected = sorted(cached, key=lambda x: x["score"], reverse=True)[:top_k]
            return {**state, "candidates": selected}

    logger.info(
        "Cache MISS: running path discovery for %s (%s) …",
        disease_name, disease_node,
    )

    # ── Full path discovery ──────────────────────────────────────────
    graph = get_graph()

    excluded = get_indicated_drugs(graph, disease_node)
    logger.info(
        "Signal detection: %d drugs excluded (already indicated)",
        len(excluded),
    )

    logger.info(
        "Discovering paths (cutoff=%d, max_per_drug=%d) …",
        MAX_PATH_HOPS,
        MAX_PATHS_PER_DRUG,
    )
    drug_paths = _discover_paths(
        graph, disease_node, MAX_PATH_HOPS, MAX_PATHS_PER_DRUG, excluded
    )

    logger.info("Found paths to %d unique compounds — scoring …", len(drug_paths))

    candidates: list[dict] = []

    for drug_node, paths in drug_paths.items():
        score = score_drug_paths(graph, paths)
        if score <= 0:
            continue

        drug_data = graph.nodes[drug_node]

        display_paths = sorted(paths, key=len)[:5]

        candidates.append(
            {
                "drug_name": drug_data.get("name"),
                "drug_node_id": drug_node,
                "drug_id": drug_data.get("identifier"),
                "score": round(score, 6),
                "paths": [path_to_readable(graph, p) for p in display_paths],
                "path_count": len(paths),
            }
        )

    candidates.sort(key=lambda x: x["score"], reverse=True)

    # ── Save full candidate list to cache ────────────────────────────
    if use_cache:
        save_path_cache(
            disease_node, MAX_PATH_HOPS, MAX_PATHS_PER_DRUG,
            candidates, disease_name,
        )

    selected = candidates[:top_k]

    logger.info(
        "Signal detection complete: %d candidates scored, top %d selected",
        len(candidates),
        len(selected),
    )

    return {**state, "candidates": selected}
