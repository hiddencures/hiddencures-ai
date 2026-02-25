#!/usr/bin/env python
"""Cache manager CLI for path-discovery cache.

Usage::

    python scripts/cache_manager.py list
    python scripts/cache_manager.py clear --disease "malignant glioma"
    python scripts/cache_manager.py clear --all
    python scripts/cache_manager.py warm --disease "malignant glioma"
"""

import argparse
import logging
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from dotenv import load_dotenv

load_dotenv()


def cmd_list() -> None:
    """Show all cached diseases with age and candidate count."""
    from pipeline.cache import list_cached_diseases

    entries = list_cached_diseases()
    if not entries:
        print("No cached path-discovery results found.")
        return

    print(f"{'Disease':<30} {'Candidates':>10} {'Hops':>5} {'Version':>8}  Generated")
    print("─" * 90)
    for e in entries:
        print(
            f"{e['disease_name']:<30} {e['candidate_count']:>10} "
            f"{e.get('max_hops', '?'):>5} {e.get('pipeline_version', '?'):>8}  "
            f"{e['generated_at']}"
        )


def cmd_clear(disease: str = None, clear_all: bool = False) -> None:
    """Clear cache for a specific disease or all diseases."""
    if clear_all:
        from pathlib import Path

        from pipeline.cache import _CACHE_ROOT

        if not _CACHE_ROOT.exists():
            print("Cache directory does not exist — nothing to clear.")
            return
        count = 0
        for f in _CACHE_ROOT.glob("*.json"):
            f.unlink()
            count += 1
        print(f"Cleared {count} cache file(s).")
        return

    if not disease:
        print("Error: provide --disease or --all")
        sys.exit(1)

    from pipeline.cache import invalidate_cache
    from pipeline.graph import find_disease_node, get_graph

    graph = get_graph()
    match = find_disease_node(graph, disease)
    if not match:
        print(f"Could not resolve disease: {disease}")
        sys.exit(1)

    node_id = match["node_id"]
    count = invalidate_cache(node_id)
    print(f"Cleared {count} cache file(s) for {match['name']} ({node_id}).")


def cmd_warm(disease: str) -> None:
    """Pre-populate cache by running signal detection only."""
    if not disease:
        print("Error: provide --disease")
        sys.exit(1)

    import uuid
    from datetime import datetime, timezone

    from pipeline.context import load_disease_context
    from pipeline.signal import detect_signals

    state = {
        "disease_name": disease,
        "run_id": str(uuid.uuid4()),
        "errors": [],
        "started_at": datetime.now(timezone.utc).isoformat(),
        "use_cache": True,
    }

    state = load_disease_context(state)
    if not state.get("disease_node_id"):
        print(f"Could not resolve disease: {disease}")
        sys.exit(1)

    print(f"Warming cache for: {state.get('disease_name')} ({state['disease_node_id']})")
    state = detect_signals(state)

    candidates = state.get("candidates", [])
    print(f"Done — {len(candidates)} candidates cached.")


def main() -> None:
    """Parse arguments and dispatch to subcommand."""
    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO"),
        format="%(asctime)s  %(name)-30s  %(levelname)-7s  %(message)s",
        datefmt="%H:%M:%S",
    )

    parser = argparse.ArgumentParser(description="Manage path-discovery cache")
    sub = parser.add_subparsers(dest="command")

    sub.add_parser("list", help="Show all cached diseases")

    clear_p = sub.add_parser("clear", help="Clear cache")
    clear_p.add_argument("--disease", help="Disease name to clear")
    clear_p.add_argument("--all", action="store_true", help="Clear entire cache")

    warm_p = sub.add_parser("warm", help="Pre-populate cache for a disease")
    warm_p.add_argument("--disease", required=True, help="Disease name to warm")

    args = parser.parse_args()

    if args.command == "list":
        cmd_list()
    elif args.command == "clear":
        cmd_clear(disease=args.disease, clear_all=args.all)
    elif args.command == "warm":
        cmd_warm(disease=args.disease)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
