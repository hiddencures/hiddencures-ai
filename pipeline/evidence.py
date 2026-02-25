"""Evidence-gathering orchestration layer.

Runs PubMed, ClinicalTrials.gov, and OpenFDA queries in parallel for each
candidate drug–disease pair, then assembles the results into evidence bundles
attached to the pipeline state.
"""

import asyncio
import logging

from agents.state import ResearchState
from pipeline.fda import get_drug_label, query_faers
from pipeline.pubmed import search_pubmed
from pipeline.trials import search_trials

logger = logging.getLogger(__name__)


async def gather_evidence_for_candidate(
    candidate: dict, disease_name: str, max_pubmed: int = 10
) -> dict:
    """Gather all evidence for a single candidate — API calls run in parallel.

    Returns the candidate dict augmented with an ``evidence`` key containing
    results from each source (or empty values on per-source failure).
    """
    drug_name: str = candidate["drug_name"]

    results = await asyncio.gather(
        search_pubmed(drug_name, disease_name, max_results=max_pubmed),
        search_trials(drug_name, disease_name),
        get_drug_label(drug_name),
        query_faers(drug_name),
        return_exceptions=True,
    )

    pubmed, trials, fda_label, faers = results

    errors: list[str] = []
    if isinstance(pubmed, Exception):
        errors.append(f"PubMed failed for {drug_name}: {pubmed}")
        pubmed = []
    if isinstance(trials, Exception):
        errors.append(f"ClinicalTrials failed for {drug_name}: {trials}")
        trials = []
    if isinstance(fda_label, Exception):
        errors.append(f"FDA label failed for {drug_name}: {fda_label}")
        fda_label = None
    if isinstance(faers, Exception):
        errors.append(f"FAERS failed for {drug_name}: {faers}")
        faers = []

    for err in errors:
        logger.warning(err)

    return {
        **candidate,
        "evidence": {
            "pubmed": pubmed,
            "trials": trials,
            "fda_label": fda_label,
            "faers": faers,
        },
        "evidence_errors": errors,
    }


async def _gather_all(
    candidates: list[dict], disease_name: str, max_pubmed: int
) -> list[dict]:
    """Run evidence gathering for all candidates concurrently."""
    return list(
        await asyncio.gather(
            *[
                gather_evidence_for_candidate(c, disease_name, max_pubmed)
                for c in candidates
            ]
        )
    )


def gather_evidence(state: ResearchState) -> ResearchState:
    """Pipeline node: gather external evidence for every candidate.

    Reads ``candidates`` and ``disease_name`` from state, enriches each
    candidate with an ``evidence`` dict, and writes the result to
    ``evidence_bundles``.
    """
    candidates = state.get("candidates", [])
    disease_name = state["disease_name"]
    max_pubmed = int(__import__("os").getenv("MAX_PUBMED_RESULTS", "10"))

    if not candidates:
        logger.warning("gather_evidence: no candidates in state, skipping")
        return {**state, "evidence_bundles": []}

    logger.info(
        "Gathering evidence for %d candidates against '%s'",
        len(candidates),
        disease_name,
    )

    bundles = asyncio.run(_gather_all(candidates, disease_name, max_pubmed))

    source_errors: list[str] = []
    for b in bundles:
        source_errors.extend(b.get("evidence_errors", []))

    return {
        **state,
        "evidence_bundles": bundles,
        "errors": state.get("errors", []) + source_errors,
    }
