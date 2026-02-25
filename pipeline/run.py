"""CLI entry point for the OpenCures AI repurposing pipeline.

Usage::

    python -m pipeline.run --disease "malignant glioma"
    python -m pipeline.run --disease "breast cancer" --top-k 15
"""

import argparse
import logging
import os
import uuid
from datetime import datetime, timezone

from agents.orchestrator import build_pipeline


def main() -> None:
    """Parse arguments and invoke the pipeline."""
    parser = argparse.ArgumentParser(
        description="Run OpenCures AI repurposing pipeline"
    )
    parser.add_argument(
        "--disease", required=True, help="Disease name to investigate"
    )
    parser.add_argument(
        "--top-k",
        type=int,
        default=int(os.getenv("TOP_K_CANDIDATES", "10")),
        help="Number of top candidates to return",
    )
    args = parser.parse_args()

    os.environ["TOP_K_CANDIDATES"] = str(args.top_k)

    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO"),
        format="%(asctime)s  %(name)-30s  %(levelname)-7s  %(message)s",
        datefmt="%H:%M:%S",
    )

    pipeline = build_pipeline()

    initial_state = {
        "disease_name": args.disease,
        "run_id": str(uuid.uuid4()),
        "errors": [],
        "started_at": datetime.now(timezone.utc).isoformat(),
    }

    print(f"Starting investigation: {args.disease}")
    print(f"Run ID: {initial_state['run_id']}")
    print(f"Top-K:  {args.top_k}\n")

    result = pipeline.invoke(initial_state)

    # ── Print results ───────────────────────────────────────────────
    candidates = result.get("candidates", [])
    if candidates:
        print(f"\n{'=' * 72}")
        print(f"Top {len(candidates)} candidate drugs for: {args.disease}")
        print(f"{'=' * 72}\n")
        for i, c in enumerate(candidates, 1):
            print(f"  #{i}  {c['drug_name']}")
            print(f"      DrugBank ID : {c['drug_id']}")
            print(f"      Graph score : {c['score']:.6f}")
            print(f"      Paths found : {c['path_count']}")
            for p in c.get("paths", []):
                print(f"        {p}")
            print()
    else:
        print("\nNo candidates found.")

    published = result.get("published_ids", [])
    print(f"Published {len(published)} hypotheses.")

    errors = result.get("errors", [])
    if errors:
        print(f"Errors encountered: {errors}")


if __name__ == "__main__":
    main()


# Allow `python -m pipeline.run …`
def __getattr__(name: str) -> None:  # pragma: no cover
    if name == "__path__":
        raise AttributeError
