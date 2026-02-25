"""CLI utility to search for disease nodes in the Hetionet graph.

Usage::

    python scripts/search_diseases.py "glioblastoma"
    python scripts/search_diseases.py "breast cancer"
"""

import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from pipeline.graph import get_graph, search_disease_nodes


def main() -> None:
    """Search for diseases matching the given term."""
    if len(sys.argv) < 2:
        print("Usage: python scripts/search_diseases.py <search_term>")
        sys.exit(1)

    query = " ".join(sys.argv[1:])
    print(f'Searching for diseases matching "{query}" …\n')

    graph = get_graph()
    results = search_disease_nodes(graph, query, limit=15)

    if not results:
        print("No matching diseases found.")
        sys.exit(0)

    print(f"{'Score':>6}  {'Identifier':<30}  {'Name'}")
    print(f"{'─' * 6}  {'─' * 30}  {'─' * 40}")

    for node_id, name, score in results:
        print(f"{score:6.1f}  {str(node_id):<30}  {name}")


if __name__ == "__main__":
    main()
