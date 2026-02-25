"""Final scoring, storage, and formatting for generated hypotheses.

Computes a weighted final score from four dimensions (LLM confidence,
evidence strength, novelty, actionability), persists records to the
hypothesis database, and provides a human-readable terminal formatter.
"""

import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Optional

from agents.state import ResearchState
from pipeline import VERSION
from storage.db import save_hypothesis

logger = logging.getLogger(__name__)

SCORING_WEIGHTS = {
    "llm_confidence": 0.40,
    "evidence_strength": 0.25,
    "novelty": 0.20,
    "actionability": 0.15,
}

_STRENGTH_SCORES = {"strong": 1.0, "moderate": 0.6, "weak": 0.3}


def compute_evidence_score(
    supporting: list[dict], contradicting: list[dict]
) -> float:
    """Score evidence quality from supporting vs contradicting items.

    Each item is weighted by its strength. The final score ranges from 0–1,
    penalised when contradicting evidence is present.
    """
    if not supporting and not contradicting:
        return 0.3  # no evidence = moderate uncertainty

    sup_total = sum(
        _STRENGTH_SCORES.get(e.get("strength", "weak"), 0.3) for e in supporting
    )
    con_total = sum(
        _STRENGTH_SCORES.get(e.get("strength", "weak"), 0.3) for e in contradicting
    )

    if sup_total + con_total == 0:
        return 0.3

    raw = sup_total / (sup_total + con_total)
    return round(min(max(raw, 0.0), 1.0), 3)


def _estimate_novelty_score(hypothesis: dict) -> float:
    """Heuristic novelty score from the LLM's assessment text."""
    text = (hypothesis.get("novelty_assessment") or "").lower()

    if any(w in text for w in ("well-established", "well established", "already approved",
                                "already indicated", "extensively studied")):
        return 0.2
    if any(w in text for w in ("previously proposed", "some prior", "been tested",
                                "completed trial")):
        return 0.5
    if any(w in text for w in ("novel", "not been proposed", "unexplored",
                                "no prior", "first")):
        return 0.9
    return 0.5


def _estimate_actionability_score(hypothesis: dict) -> float:
    """Heuristic actionability score from validation cost/complexity."""
    cost_text = (hypothesis.get("estimated_validation_cost") or "").lower()
    validation_text = (hypothesis.get("suggested_validation") or "").lower()

    if any(w in cost_text for w in ("$1,000", "$5,000", "thousand", "low")):
        return 0.9
    if any(w in cost_text for w in ("$10,000", "$50,000", "tens of thousands",
                                     "moderate")):
        return 0.7
    if any(w in cost_text for w in ("$100,000", "hundreds of thousands")):
        return 0.5
    if any(w in cost_text for w in ("million", "$1,000,000", "clinical trial")):
        return 0.3
    if "in vitro" in validation_text or "cell line" in validation_text:
        return 0.8
    if "animal" in validation_text or "mouse" in validation_text:
        return 0.6
    if "clinical" in validation_text or "phase" in validation_text:
        return 0.4
    return 0.5


def compute_final_score(hypothesis: dict) -> float:
    """Weighted blend of LLM confidence, evidence, novelty, and actionability."""
    llm_confidence = hypothesis.get("confidence_score", 0.5)
    evidence_score = compute_evidence_score(
        hypothesis.get("supporting_evidence", []),
        hypothesis.get("contradicting_evidence", []),
    )
    novelty_score = _estimate_novelty_score(hypothesis)
    actionability_score = _estimate_actionability_score(hypothesis)

    weighted = (
        llm_confidence * SCORING_WEIGHTS["llm_confidence"]
        + evidence_score * SCORING_WEIGHTS["evidence_strength"]
        + novelty_score * SCORING_WEIGHTS["novelty"]
        + actionability_score * SCORING_WEIGHTS["actionability"]
    )

    final = round(min(max(weighted, 0.0), 1.0), 3)

    hypothesis["_scores"] = {
        "llm_confidence": round(llm_confidence, 3),
        "evidence_strength": round(evidence_score, 3),
        "novelty": round(novelty_score, 3),
        "actionability": round(actionability_score, 3),
        "final": final,
    }

    return final


# ── Human-readable formatter ─────────────────────────────────────────────

def format_hypothesis_summary(h: dict, rank: int) -> str:
    """Format a single hypothesis as a readable terminal block."""
    lines: list[str] = []
    scores = h.get("_scores", {})
    final = scores.get("final", h.get("confidence_score", 0))

    lines.append(f"\n{'=' * 72}")
    lines.append(f"  HYPOTHESIS #{rank}: {h.get('drug_name')} → {h.get('disease_name')}")
    lines.append(f"{'=' * 72}")

    lines.append(f"\n  Final Score: {final:.3f}")
    if scores:
        lines.append(
            f"    LLM confidence: {scores.get('llm_confidence', 0):.2f}  |  "
            f"Evidence: {scores.get('evidence_strength', 0):.2f}  |  "
            f"Novelty: {scores.get('novelty', 0):.2f}  |  "
            f"Actionability: {scores.get('actionability', 0):.2f}"
        )

    lines.append(f"\n  Proposed Mechanism:")
    lines.append(f"    {h.get('proposed_mechanism', 'N/A')}")

    pathway = h.get("mechanistic_pathway", [])
    if pathway:
        lines.append(f"\n  Mechanistic Pathway:")
        for step in pathway:
            lines.append(f"    → {step}")

    lines.append(f"\n  Biological Plausibility:")
    lines.append(f"    {h.get('biological_plausibility', 'N/A')}")

    sup = h.get("supporting_evidence", [])
    if sup:
        lines.append(f"\n  Supporting Evidence ({len(sup)}):")
        for e in sup:
            strength = e.get("strength", "?")
            lines.append(f"    [{strength}] {e.get('source', '?')}: {e.get('description', '')}")
            if e.get("url"):
                lines.append(f"           {e['url']}")

    con = h.get("contradicting_evidence", [])
    if con:
        lines.append(f"\n  Contradicting Evidence ({len(con)}):")
        for e in con:
            strength = e.get("strength", "?")
            lines.append(f"    [{strength}] {e.get('source', '?')}: {e.get('description', '')}")
    else:
        lines.append(f"\n  Contradicting Evidence: None identified")

    gaps = h.get("evidence_gaps", [])
    if gaps:
        lines.append(f"\n  Evidence Gaps:")
        for g in gaps:
            lines.append(f"    • {g}")

    lines.append(f"\n  Confidence Reasoning:")
    lines.append(f"    {h.get('confidence_reasoning', 'N/A')}")

    lines.append(f"\n  Novelty Assessment:")
    lines.append(f"    {h.get('novelty_assessment', 'N/A')}")

    lines.append(f"\n  Suggested Validation:")
    lines.append(f"    {h.get('suggested_validation', 'N/A')}")
    lines.append(f"    Estimated cost: {h.get('estimated_validation_cost', 'N/A')}")

    return "\n".join(lines)


# ── Pipeline node ────────────────────────────────────────────────────────

def _extract_pubmed_ids(bundle: dict) -> list[str]:
    """Pull PMIDs from an evidence bundle."""
    return [
        p["pmid"]
        for p in bundle.get("evidence", {}).get("pubmed", [])
        if p.get("pmid")
    ]


def _extract_trial_ids(bundle: dict) -> list[str]:
    """Pull NCT IDs from an evidence bundle."""
    return [
        t["nct_id"]
        for t in bundle.get("evidence", {}).get("trials", [])
        if t.get("nct_id")
    ]


def score_and_store(state: ResearchState) -> ResearchState:
    """Pipeline node: apply final scoring and persist to the hypothesis DB."""
    hypotheses = state.get("hypotheses", [])
    bundles = state.get("evidence_bundles", [])
    min_confidence = float(
        __import__("os").getenv("MIN_PUBLISH_CONFIDENCE", "0.0")
    )

    if not hypotheses:
        logger.warning("score_and_store: no hypotheses to score")
        return {**state, "published_ids": []}

    published_ids: list[str] = []
    scored_hypotheses: list[dict] = []

    for i, hypothesis in enumerate(hypotheses):
        bundle = bundles[i] if i < len(bundles) else {}

        final_score = compute_final_score(hypothesis)

        record_id = str(uuid.uuid4())

        record = {
            "id": record_id,
            "drug_name": hypothesis.get("drug_name", bundle.get("drug_name")),
            "drug_id": bundle.get("drug_id"),
            "disease_name": state["disease_name"],
            "disease_doid": state.get("disease_doid"),
            "confidence_score": final_score,
            "proposed_mechanism": hypothesis.get("proposed_mechanism"),
            "mechanistic_pathway": hypothesis.get("mechanistic_pathway"),
            "biological_plausibility": hypothesis.get("biological_plausibility"),
            "supporting_evidence": hypothesis.get("supporting_evidence"),
            "contradicting_evidence": hypothesis.get("contradicting_evidence"),
            "evidence_gaps": hypothesis.get("evidence_gaps"),
            "confidence_reasoning": hypothesis.get("confidence_reasoning"),
            "novelty_assessment": hypothesis.get("novelty_assessment"),
            "suggested_validation": hypothesis.get("suggested_validation"),
            "estimated_validation_cost": hypothesis.get("estimated_validation_cost"),
            "graph_paths": bundle.get("paths"),
            "pubmed_ids": _extract_pubmed_ids(bundle),
            "trial_ids": _extract_trial_ids(bundle),
            "reasoning_chain": hypothesis.get("reasoning_chain"),
            "status": "published" if final_score >= min_confidence else "draft",
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "model_version": hypothesis.get("model_version", "unknown"),
            "pipeline_version": VERSION,
            "run_id": state["run_id"],
        }

        try:
            save_hypothesis(record)
            published_ids.append(record_id)
            logger.info(
                "Saved hypothesis %s: %s → %s (score=%.3f)",
                record_id[:8], record["drug_name"], record["disease_name"],
                final_score,
            )
        except Exception as exc:
            logger.error("Failed to save hypothesis: %s", exc)

        hypothesis["_record_id"] = record_id
        scored_hypotheses.append(hypothesis)

    return {
        **state,
        "hypotheses": scored_hypotheses,
        "published_ids": published_ids,
        "completed_at": datetime.now(timezone.utc).isoformat(),
    }
