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
    bundles = result.get("evidence_bundles", [])
    candidates = result.get("candidates", [])
    items = bundles if bundles else candidates

    if items:
        print(f"\n{'=' * 72}")
        print(f"Top {len(items)} candidate drugs for: {args.disease}")
        print(f"{'=' * 72}")
        for i, c in enumerate(items, 1):
            print(f"\n  #{i}  {c['drug_name']}")
            print(f"      DrugBank ID : {c['drug_id']}")
            print(f"      Graph score : {c['score']:.6f}")
            print(f"      Paths found : {c['path_count']}")
            for p in c.get("paths", []):
                print(f"        {p}")

            ev = c.get("evidence")
            if ev is None:
                continue

            print(f"\n      {'─' * 50}")
            print("      Evidence summary:")

            # PubMed
            papers = ev.get("pubmed", [])
            print(f"        PubMed papers       : {len(papers)}")
            for p in papers[:3]:
                year_str = f" ({p['year']})" if p.get("year") else ""
                print(f"          • {p['title'][:80]}{year_str}")
            if len(papers) > 3:
                print(f"          … and {len(papers) - 3} more")

            # Clinical trials
            trials = ev.get("trials", [])
            print(f"        Clinical trials     : {len(trials)}")
            for t in trials:
                phase_str = ", ".join(t.get("phase", [])) or "N/A"
                stopped = ""
                if t.get("why_stopped"):
                    stopped = f"  [why: {t['why_stopped'][:60]}]"
                print(
                    f"          • {t.get('nct_id', '?')} "
                    f"({t.get('status', '?')}, {phase_str}){stopped}"
                )

            # FDA label
            label = ev.get("fda_label")
            if label:
                moa = label.get("mechanism_of_action")
                print(f"        FDA MoA             : {'yes' if moa else 'no'}")
                if moa:
                    print(f"          {moa[:120]}…" if len(moa or "") > 120 else f"          {moa}")
            else:
                print("        FDA MoA             : not found")

            # FAERS
            faers = ev.get("faers", [])
            if faers:
                top_terms = ", ".join(f["term"] for f in faers[:5])
                print(f"        FAERS top events    : {top_terms}")
            else:
                print("        FAERS top events    : none")

            # Flag zero-evidence candidates
            total = len(papers) + len(trials) + (1 if label else 0)
            if total == 0:
                print("        ⚠  NO EVIDENCE from any source — possible name mismatch")

            errs = c.get("evidence_errors", [])
            if errs:
                print(f"        Errors: {errs}")

    else:
        print("\nNo candidates found.")

    published = result.get("published_ids", [])
    print(f"\nPublished {len(published)} hypotheses.")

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
