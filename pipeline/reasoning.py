"""LLM reasoning agent for drug-repurposing hypothesis generation.

Takes evidence bundles (graph paths, PubMed abstracts, clinical trials,
FDA labels) and uses Claude to produce structured, scientifically rigorous
hypotheses with transparent reasoning chains.
"""

import json
import logging
import os
import re
from datetime import datetime, timezone
from typing import Optional

import anthropic
from pydantic import BaseModel, Field, ValidationError

from agents.state import ResearchState

logger = logging.getLogger(__name__)

MODEL = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-6")
FALLBACK_MODEL = os.getenv("ANTHROPIC_FALLBACK_MODEL", "claude-3-5-sonnet-20241022")
MAX_TOKENS = int(os.getenv("REASONING_MAX_TOKENS", "16384"))


# ── Pydantic output schema ──────────────────────────────────────────────

class EvidenceItem(BaseModel):
    """A single piece of evidence referenced by the hypothesis."""

    source: str
    description: str
    strength: str = Field(description="strong | moderate | weak")
    url: Optional[str] = None


class HypothesisSchema(BaseModel):
    """Structured output schema for a drug-repurposing hypothesis."""

    drug_name: str
    drug_generic_name: str
    disease_name: str
    proposed_mechanism: str
    mechanistic_pathway: list[str]
    biological_plausibility: str
    supporting_evidence: list[EvidenceItem]
    contradicting_evidence: list[EvidenceItem]
    evidence_gaps: list[str]
    confidence_score: float = Field(ge=0.0, le=1.0)
    confidence_reasoning: str
    novelty_assessment: str
    suggested_validation: str
    estimated_validation_cost: str
    reasoning_chain: str
    generated_at: str
    model_version: str
    verbose_mode: bool = False


# ── System prompt ────────────────────────────────────────────────────────

SYSTEM_PROMPT = """\
You are an expert biomedical researcher specializing in computational drug \
repurposing. Your task is to evaluate whether an existing approved drug might \
be effective for a disease it was not originally designed to treat.

You will be provided with:
1. A target disease and any available clinical description
2. A candidate drug with its FDA-approved mechanism of action
3. Knowledge-graph paths connecting the drug to the disease through shared \
biological entities (genes, pathways, pharmacologic classes)
4. PubMed literature abstracts co-mentioning the drug and disease
5. Clinical trial history — pay special attention to TERMINATED or WITHDRAWN \
trials and their stated reasons
6. FDA adverse-event data (FAERS)

YOUR REASONING APPROACH — follow these steps IN ORDER:

Step 1  UNDERSTAND THE BIOLOGY: What is the drug's known mechanism? What are \
the key molecular drivers of this disease?

Step 2  TRACE THE GRAPH PATHS: For each knowledge-graph path, explain in \
plain biological language what the connection means. Which paths are \
mechanistically plausible and which are merely statistical?

Step 3  EVALUATE LITERATURE: What do the PubMed abstracts actually show? \
Distinguish direct experimental evidence from tangential mentions. If no \
literature exists, state "evidence is absent" — do not speculate.

Step 4  INTERPRET TRIAL HISTORY: If clinical trials exist, what were their \
outcomes? For any TERMINATED or WITHDRAWN trial, specifically address: \
(a) why it was stopped, (b) whether the reason was safety, efficacy, \
funding, or enrollment, and (c) how this affects your confidence. A trial \
terminated for non-safety reasons (funding, enrollment) is a POSITIVE signal \
— it means someone thought this was worth testing.

Step 5  SEARCH FOR CONTRADICTIONS: Actively look for reasons this hypothesis \
might be WRONG. Are there biological mechanisms that would work against \
efficacy? Does the drug's side-effect profile create risks for this patient \
population? Is there negative evidence in the literature?

Step 6  ASSESS CONFIDENCE: Assign a confidence score between 0.0 and 1.0. \
Be honest — most repurposing hypotheses should score between 0.3 and 0.7. \
A score above 0.8 requires direct experimental evidence. A score below 0.3 \
means the connection is purely computational with no biological support. \
Explain your score explicitly.

Step 7  PROPOSE VALIDATION: Describe the simplest, cheapest experiment that \
could provide initial evidence for or against this hypothesis. Give a rough \
cost estimate (order of magnitude). Think about what a researcher with a \
limited budget could do first.

CRITICAL RULES:
- Your reasoning_chain field MUST contain your full step-by-step thinking \
BEFORE you reach conclusions. This is essential for scientific transparency.
- NEVER fabricate citations, PMIDs, or trial IDs. Only reference evidence \
that was provided to you.
- If evidence is sparse, say so. "Insufficient evidence to assess" is a \
valid and valuable conclusion.
- Do NOT be optimistic. Balanced scientific honesty is the standard.

OUTPUT CONCISENESS RULES:
Your reasoning_chain is your private scratchpad — think exhaustively, follow \
every thread, consider contradictions. No length limit. But ALL other fields \
must be concise and precise. A researcher reading your hypothesis should be \
able to understand it in 2 minutes. Verbosity is not thoroughness — it is noise.

Strict word limits for published fields:
- proposed_mechanism: 2-3 sentences maximum
- biological_plausibility: 2-3 sentences maximum
- mechanistic_pathway: 3-5 steps, one short sentence each
- suggested_validation: 3-4 sentences maximum
- estimated_validation_cost: one short sentence (e.g. "$15,000-30,000 for \
3-month academic lab study")
- confidence_reasoning: 3-4 sentences maximum
- novelty_assessment: 1-2 sentences maximum
- supporting_evidence descriptions: one sentence each
- contradicting_evidence descriptions: one sentence each
- evidence_gaps: one sentence each

Respond ONLY with a valid JSON object. No markdown fences, no commentary \
outside the JSON."""


# ── Prompt builder ───────────────────────────────────────────────────────

def _format_pubmed(papers: list[dict]) -> str:
    """Format PubMed papers into a readable summary for the prompt."""
    if not papers:
        return "No relevant PubMed literature found for this drug-disease pair."

    lines: list[str] = []
    for i, p in enumerate(papers, 1):
        year = f" ({p['year']})" if p.get("year") else ""
        lines.append(f"**Paper {i}:** {p.get('title', 'Untitled')}{year}")
        lines.append(f"  PMID: {p.get('pmid', 'N/A')}")
        lines.append(f"  URL: {p.get('url', 'N/A')}")
        abstract = p.get("abstract", "").strip()
        if abstract:
            if len(abstract) > 800:
                abstract = abstract[:800] + "…"
            lines.append(f"  Abstract: {abstract}")
        lines.append("")
    return "\n".join(lines)


def _format_trials(trials: list[dict]) -> str:
    """Format clinical trials with emphasis on terminated/withdrawn."""
    if not trials:
        return "No clinical trials found for this drug-disease combination."

    lines: list[str] = []
    for t in trials:
        phase = ", ".join(t.get("phase", [])) or "N/A"
        status = t.get("status", "Unknown")
        nct = t.get("nct_id", "N/A")
        title = t.get("title", "Untitled")
        lines.append(f"**{nct}** — {title}")
        lines.append(f"  Status: {status} | Phase: {phase}")
        if t.get("url"):
            lines.append(f"  URL: {t['url']}")
        why = t.get("why_stopped")
        if why:
            lines.append(f"  *** WHY STOPPED: {why} ***")
        lines.append("")
    return "\n".join(lines)


def _format_fda(label: Optional[dict], faers: list[dict]) -> str:
    """Format FDA label and FAERS data."""
    parts: list[str] = []

    if label:
        moa = label.get("mechanism_of_action")
        source = label.get("moa_source", "unknown")
        if moa:
            parts.append(f"**Mechanism of Action** (source: {source}):\n{moa}\n")
        pharma = label.get("pharmacodynamics")
        if pharma:
            if len(pharma) > 500:
                pharma = pharma[:500] + "…"
            parts.append(f"**Pharmacodynamics:** {pharma}\n")
        indications = label.get("indications")
        if indications:
            if len(indications) > 300:
                indications = indications[:300] + "…"
            parts.append(f"**Approved Indications:** {indications}\n")
        pc = label.get("pharm_classes")
        if pc:
            parts.append(f"**Pharmacological Classes:** {pc}\n")
    else:
        parts.append("No FDA label data available for this drug.\n")

    if faers:
        terms = ", ".join(f"{e['term']} ({e['count']})" for e in faers[:10])
        parts.append(f"**Top FAERS Adverse Events:** {terms}")
    else:
        parts.append("No FAERS adverse event data available.")

    return "\n".join(parts)


def build_reasoning_prompt(
    bundle: dict, disease_name: str, disease_description: Optional[str]
) -> str:
    """Assemble the full user prompt from an evidence bundle."""
    drug_name = bundle.get("drug_name", "Unknown drug")
    drug_id = bundle.get("drug_id", "Unknown")
    evidence = bundle.get("evidence", {})

    pubmed_section = _format_pubmed(evidence.get("pubmed", []))
    trial_section = _format_trials(evidence.get("trials", []))
    fda_section = _format_fda(
        evidence.get("fda_label"), evidence.get("faers", [])
    )
    graph_paths = "\n".join(f"  - {p}" for p in bundle.get("paths", []))

    return f"""\
## Target Disease: {disease_name}
{disease_description or "No clinical description available."}

## Candidate Drug: {drug_name} (DrugBank: {drug_id})
**Knowledge Graph Score:** {bundle.get('score', 0):.3f}
**Number of connecting paths:** {bundle.get('path_count', 0)}

## Knowledge Graph Paths
These paths show how {drug_name} connects to {disease_name} through shared \
biological entities in the Hetionet knowledge graph:
{graph_paths or "  No graph paths available."}

## FDA Drug Information
{fda_section}

## PubMed Literature
{pubmed_section}

## Clinical Trial History
{trial_section}

---

Analyze whether {drug_name} might be repurposed for {disease_name}.

Respond with a JSON object using this exact schema:
{{
  "drug_name": "{drug_name}",
  "drug_generic_name": "the generic/INN name of the drug",
  "disease_name": "{disease_name}",
  "proposed_mechanism": "plain English explanation of HOW the drug might work for this disease",
  "mechanistic_pathway": ["step 1", "step 2", "..."],
  "biological_plausibility": "assessment of how well the biology holds together",
  "supporting_evidence": [
    {{"source": "source name", "description": "what it shows", "strength": "strong|moderate|weak", "url": "optional URL"}}
  ],
  "contradicting_evidence": [
    {{"source": "source name", "description": "what it shows", "strength": "strong|moderate|weak", "url": "optional URL"}}
  ],
  "evidence_gaps": ["gap 1", "gap 2"],
  "confidence_score": 0.0,
  "confidence_reasoning": "explicit reasoning for the score assigned",
  "novelty_assessment": "has this been proposed or tested before?",
  "suggested_validation": "what is the simplest experiment to test this?",
  "estimated_validation_cost": "rough order of magnitude cost",
  "reasoning_chain": "YOUR FULL STEP-BY-STEP REASONING — write this FIRST before filling other fields"
}}"""


# ── JSON parser with fallback ────────────────────────────────────────────

def _extract_json(text: str) -> Optional[dict]:
    """Extract JSON from LLM response, handling markdown fences."""
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*\n?(.*?)```", text, re.DOTALL)
    if fence:
        text = fence.group(1).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        brace_start = text.find("{")
        brace_end = text.rfind("}")
        if brace_start != -1 and brace_end > brace_start:
            try:
                return json.loads(text[brace_start : brace_end + 1])
            except json.JSONDecodeError:
                return None
    return None


def parse_hypothesis_json(
    raw_text: str, bundle: dict, disease_name: str
) -> dict:
    """Parse and validate the LLM JSON response into a Hypothesis dict.

    Falls back to a minimal hypothesis if the model returns malformed output.
    """
    data = _extract_json(raw_text)

    if data is None:
        logger.warning(
            "Failed to parse JSON for %s — using fallback",
            bundle.get("drug_name"),
        )
        return _fallback_hypothesis(raw_text, bundle, disease_name)

    data.setdefault("drug_name", bundle.get("drug_name", "Unknown"))
    data.setdefault("drug_generic_name", bundle.get("drug_name", "Unknown"))
    data.setdefault("disease_name", disease_name)
    data.setdefault("generated_at", datetime.now(timezone.utc).isoformat())
    data.setdefault("model_version", MODEL)

    try:
        validated = HypothesisSchema(**data)
        return validated.dict()
    except ValidationError as exc:
        logger.warning(
            "Validation failed for %s: %s — using raw data with defaults",
            bundle.get("drug_name"),
            exc.errors()[:3],
        )
        data.setdefault("proposed_mechanism", "Unable to parse structured mechanism")
        data.setdefault("mechanistic_pathway", [])
        data.setdefault("biological_plausibility", "Unable to assess")
        data.setdefault("supporting_evidence", [])
        data.setdefault("contradicting_evidence", [])
        data.setdefault("evidence_gaps", ["LLM response was partially malformed"])
        data.setdefault("confidence_score", 0.3)
        data.setdefault("confidence_reasoning", "Low confidence due to parsing issues")
        data.setdefault("novelty_assessment", "Unable to assess")
        data.setdefault("suggested_validation", "Unable to assess")
        data.setdefault("estimated_validation_cost", "Unable to assess")
        data.setdefault("reasoning_chain", raw_text[:2000])
        return data


def _fallback_hypothesis(
    raw_text: str, bundle: dict, disease_name: str
) -> dict:
    """Build a minimal hypothesis when JSON parsing fails entirely."""
    return {
        "drug_name": bundle.get("drug_name", "Unknown"),
        "drug_generic_name": bundle.get("drug_name", "Unknown"),
        "disease_name": disease_name,
        "proposed_mechanism": "LLM response could not be parsed into structured format",
        "mechanistic_pathway": [],
        "biological_plausibility": "Unable to assess — raw response preserved in reasoning_chain",
        "supporting_evidence": [],
        "contradicting_evidence": [],
        "evidence_gaps": ["Complete response parsing failure"],
        "confidence_score": 0.2,
        "confidence_reasoning": "Assigned minimum score due to parsing failure",
        "novelty_assessment": "Unable to assess",
        "suggested_validation": "Unable to assess",
        "estimated_validation_cost": "Unable to assess",
        "reasoning_chain": raw_text[:3000],
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "model_version": MODEL,
    }


def _call_with_retry(
    client: anthropic.Anthropic, prompt: str
) -> anthropic.types.Message:
    """Call the model with additional outer retries for persistent overload.

    The SDK handles its own internal retries (up to max_retries), but 529
    overload can persist beyond that window.  This wrapper adds 3 outer
    retries with 30-second waits to ride out transient capacity issues.
    """
    import time

    outer_attempts = 3
    for attempt in range(1, outer_attempts + 1):
        try:
            return client.messages.create(
                model=MODEL,
                max_tokens=MAX_TOKENS,
                system=SYSTEM_PROMPT,
                messages=[{"role": "user", "content": prompt}],
            )
        except anthropic.APIStatusError as exc:
            if exc.status_code == 529 and attempt < outer_attempts:
                wait = 30 * attempt
                logger.warning(
                    "Model overloaded (attempt %d/%d), waiting %ds …",
                    attempt, outer_attempts, wait,
                )
                time.sleep(wait)
                continue
            raise


# ── Pipeline node ────────────────────────────────────────────────────────

def reason_and_hypothesize(state: ResearchState) -> ResearchState:
    """Pipeline node: run Claude reasoning for each evidence bundle.

    Processes evidence bundles sequentially (each is an independent API call),
    parses the structured JSON output, and returns the updated state with
    ``hypotheses`` and ``reasoning_chains``.
    """
    bundles = state.get("evidence_bundles", [])
    disease_name = state["disease_name"]
    disease_description = state.get("disease_description", "")

    if not bundles:
        logger.warning("reason_and_hypothesize: no evidence bundles, skipping")
        return {**state, "hypotheses": [], "reasoning_chains": []}

    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        err = "ANTHROPIC_API_KEY not set — cannot run reasoning agent"
        logger.error(err)
        return {
            **state,
            "hypotheses": [],
            "reasoning_chains": [],
            "errors": state.get("errors", []) + [err],
        }

    client = anthropic.Anthropic(api_key=api_key, max_retries=5)

    hypotheses: list[dict] = []
    reasoning_chains: list[str] = []
    errors = list(state.get("errors", []))

    for i, bundle in enumerate(bundles):
        drug_name = bundle.get("drug_name", "Unknown")
        logger.info(
            "Reasoning [%d/%d]: %s → %s",
            i + 1, len(bundles), drug_name, disease_name,
        )

        prompt = build_reasoning_prompt(bundle, disease_name, disease_description)

        try:
            response = _call_with_retry(client, prompt)
            raw_text = response.content[0].text
            used_model = response.model
            logger.info(
                "Reasoning response for %s: %d chars, model=%s, stop=%s",
                drug_name, len(raw_text), used_model, response.stop_reason,
            )

            if response.stop_reason == "max_tokens":
                logger.warning(
                    "Response truncated for %s — consider increasing "
                    "REASONING_MAX_TOKENS or reducing prompt size",
                    drug_name,
                )

            hypothesis = parse_hypothesis_json(raw_text, bundle, disease_name)
            hypothesis["model_version"] = used_model
            hypotheses.append(hypothesis)
            reasoning_chains.append(hypothesis.get("reasoning_chain", ""))

        except anthropic.APIError as exc:
            err = f"Anthropic API error for {drug_name}: {exc}"
            logger.error(err)
            errors.append(err)
        except Exception as exc:
            err = f"Reasoning failed for {drug_name}: {exc}"
            logger.error(err)
            errors.append(err)

    logger.info(
        "Reasoning complete: %d/%d hypotheses generated",
        len(hypotheses), len(bundles),
    )

    return {
        **state,
        "hypotheses": hypotheses,
        "reasoning_chains": reasoning_chains,
        "errors": errors,
    }
