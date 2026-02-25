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

from dotenv import load_dotenv

from agents.orchestrator import build_pipeline

load_dotenv()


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
    parser.add_argument(
        "--no-cache",
        action="store_true",
        help="Bypass path-discovery cache and force fresh computation",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Include full reasoning chain in terminal output",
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
        "use_cache": not args.no_cache,
    }

    print(f"Starting investigation: {args.disease}")
    print(f"Run ID: {initial_state['run_id']}")
    print(f"Top-K:  {args.top_k}")
    print(f"Cache:  {'disabled' if args.no_cache else 'enabled'}\n")

    result = pipeline.invoke(initial_state)

    # ── Print results ───────────────────────────────────────────────
    from pipeline.scoring import format_hypothesis_summary

    hypotheses = result.get("hypotheses", [])
    if hypotheses:
        for i, h in enumerate(hypotheses, 1):
            print(format_hypothesis_summary(h, i, verbose=args.verbose))
        print()
    else:
        candidates = result.get("candidates", [])
        if candidates:
            print(f"\n{len(candidates)} candidates found but no hypotheses generated.")
            print("(Is ANTHROPIC_API_KEY set?)")
        else:
            print("\nNo candidates found.")

    published = result.get("published_ids", [])
    print(f"Published {len(published)} hypotheses to database.")

    errors = result.get("errors", [])
    if errors:
        print(f"\nErrors ({len(errors)}):")
        for e in errors:
            print(f"  • {e}")


if __name__ == "__main__":
    main()


# Allow `python -m pipeline.run …`
def __getattr__(name: str) -> None:  # pragma: no cover
    if name == "__path__":
        raise AttributeError
