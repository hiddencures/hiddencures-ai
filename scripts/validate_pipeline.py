"""Validate signal detection against known repurposing cases.

Tests three conditions that a working pipeline must satisfy:

1. **metformin -> colon cancer** — metformin should be detected as a
   candidate (it has graph paths through shared gene targets).
2. **aspirin -> colon cancer** — aspirin (Acetylsalicylic acid in Hetionet)
   should be detected as a candidate.
3. **sildenafil -> multiple sclerosis** — sildenafil should be *excluded*
   because it already palliates MS in the knowledge graph.

Usage::

    python scripts/validate_pipeline.py
"""

import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import logging

from pipeline.graph import find_disease_node, get_graph
from pipeline.signal import (
    _discover_paths,
    get_indicated_drugs,
    score_drug_paths,
    MAX_PATH_HOPS,
    MAX_PATHS_PER_DRUG,
)

logging.basicConfig(level="WARNING")


def main() -> None:
    """Run the three validation cases and report results."""
    graph = get_graph()
    passes = 0
    failures = 0

    # ── Case 1 & 2: drug candidates for colon cancer ───────────────
    colon = find_disease_node(graph, "colon cancer")
    if not colon:
        print("FAIL: could not resolve 'colon cancer' in graph")
        sys.exit(1)

    colon_name = colon["name"]
    colon_id = colon["id"]
    print(f"Disease: {colon_name} ({colon_id})")

    excluded_colon = get_indicated_drugs(graph, colon_id)
    drug_paths = _discover_paths(
        graph, colon_id, MAX_PATH_HOPS, MAX_PATHS_PER_DRUG, excluded_colon
    )

    # Case 1: metformin (DB00331)
    met_id = "DB00331"
    if met_id in drug_paths:
        score = score_drug_paths(graph, drug_paths[met_id])
        print(
            f"  PASS  metformin -> {colon_name}  "
            f"(detected, {len(drug_paths[met_id])} paths, score={score:.4f})"
        )
        passes += 1
    else:
        print(f"  FAIL  metformin -> {colon_name}  (NOT detected)")
        failures += 1

    # Case 2: aspirin = Acetylsalicylic acid (DB00945)
    asp_id = "DB00945"
    if asp_id in drug_paths:
        score = score_drug_paths(graph, drug_paths[asp_id])
        asp_name = graph.nodes[asp_id].get("name", asp_id)
        print(
            f"  PASS  aspirin -> {colon_name}  "
            f"(detected as '{asp_name}', {len(drug_paths[asp_id])} paths, "
            f"score={score:.4f})"
        )
        passes += 1
    else:
        print(f"  FAIL  aspirin -> {colon_name}  (NOT detected)")
        failures += 1

    # ── Case 3: sildenafil should be excluded for a disease it palliates
    # Sildenafil (DB00203) palliates multiple sclerosis in Hetionet.
    ms = find_disease_node(graph, "multiple sclerosis")
    if not ms:
        print("FAIL: could not resolve 'multiple sclerosis' in graph")
        sys.exit(1)

    ms_name = ms["name"]
    ms_id = ms["id"]
    print(f"Disease: {ms_name} ({ms_id})")

    excluded_ms = get_indicated_drugs(graph, ms_id)
    sil_id = "DB00203"
    sil_name = graph.nodes[sil_id].get("name", sil_id)

    if sil_id in excluded_ms:
        print(
            f"  PASS  {sil_name} -> {ms_name}  "
            f"(correctly excluded — already palliates)"
        )
        passes += 1
    else:
        print(
            f"  FAIL  {sil_name} -> {ms_name}  "
            f"(should be excluded but was not)"
        )
        failures += 1

    # ── Summary ─────────────────────────────────────────────────────
    print(f"\nValidation: {passes}/{passes + failures} cases passed")
    if failures:
        print("Pipeline validation FAILED.")
        sys.exit(1)
    else:
        print("Pipeline is working correctly.")


if __name__ == "__main__":
    main()
