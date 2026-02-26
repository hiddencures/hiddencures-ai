# Pipeline Design — HiddenCures

Detailed technical specification for the agentic pipeline. This document is intended to guide implementation in Cursor.

---

## Pipeline Overview

The pipeline runs as a LangGraph stateful workflow. Each node in the graph is a Python function that takes the current state and returns an updated state. Nodes can be retried independently on failure, and the full state is serializable for checkpointing.

```python
# agents/orchestrator.py — entry point

from langgraph.graph import StateGraph, END
from .state import ResearchState
from pipeline.signal import detect_signals
from pipeline.evidence import gather_evidence  
from pipeline.reasoning import reason_and_hypothesize
from pipeline.scoring import score_and_store

def build_pipeline():
    graph = StateGraph(ResearchState)
    
    graph.add_node("load_context", load_disease_context)
    graph.add_node("detect_signals", detect_signals)
    graph.add_node("gather_evidence", gather_evidence)
    graph.add_node("reason", reason_and_hypothesize)
    graph.add_node("score_and_store", score_and_store)
    
    graph.set_entry_point("load_context")
    graph.add_edge("load_context", "detect_signals")
    graph.add_edge("detect_signals", "gather_evidence")
    graph.add_edge("gather_evidence", "reason")
    graph.add_edge("reason", "score_and_store")
    graph.add_edge("score_and_store", END)
    
    return graph.compile()
```

---

## State Definition

```python
# agents/state.py

from typing import TypedDict, Optional
from datetime import datetime
from dataclasses import dataclass

class ResearchState(TypedDict):
    # Input
    disease_name: str
    run_id: str
    
    # After load_context
    disease_node_id: Optional[str]
    disease_description: Optional[str]
    disease_doid: Optional[str]
    
    # After detect_signals  
    candidates: Optional[list[dict]]   # [{drug_name, drug_id, score, paths}]
    
    # After gather_evidence
    evidence_bundles: Optional[list[dict]]
    
    # After reason
    hypotheses: Optional[list[dict]]
    reasoning_chains: Optional[list[str]]
    
    # After score_and_store
    published_ids: Optional[list[str]]
    
    # Metadata
    errors: list[str]
    started_at: str
    completed_at: Optional[str]
```

---

## Node 1: Load Disease Context (`load_disease_context`)

```python
# pipeline/context.py

def load_disease_context(state: ResearchState) -> ResearchState:
    """
    Resolve disease name to a knowledge graph node and fetch basic description.
    Handles fuzzy matching for disease name variants.
    """
    disease_name = state["disease_name"]
    
    # 1. Load Hetionet graph (cached singleton)
    graph = get_graph()
    
    # 2. Find matching disease node — fuzzy match on name
    disease_node = find_disease_node(graph, disease_name)
    
    if not disease_node:
        state["errors"].append(f"Disease '{disease_name}' not found in knowledge graph")
        # Continue anyway — we can still search literature even without graph paths
        return state
    
    # 3. Fetch disease description from Disease Ontology API
    doid = disease_node.get("identifier")
    description = fetch_disease_description(doid)  # calls OLS API
    
    return {
        **state,
        "disease_node_id": disease_node["id"],
        "disease_description": description,
        "disease_doid": doid
    }


def find_disease_node(graph: nx.Graph, disease_name: str) -> Optional[dict]:
    """Fuzzy match disease name against all Disease nodes in graph."""
    from rapidfuzz import process, fuzz
    
    disease_nodes = [
        (node, data) for node, data in graph.nodes(data=True)
        if data.get("kind") == "Disease"
    ]
    
    names = [(node, data["name"]) for node, data in disease_nodes]
    match = process.extractOne(
        disease_name, 
        [n[1] for n in names],
        scorer=fuzz.WRatio,
        score_cutoff=85
    )
    
    if match:
        idx = [n[1] for n in names].index(match[0])
        node_id, node_name = names[idx]
        return {"id": node_id, **graph.nodes[node_id]}
    
    return None
```

---

## Node 2: Signal Detection (`detect_signals`)

```python
# pipeline/signal.py

import networkx as nx
from typing import Optional

# Path type weights — which relationship types carry more repurposing signal
PATH_TYPE_WEIGHTS = {
    "Compound-binds-Gene": 1.0,
    "Compound-upregulates-Gene": 0.9,
    "Compound-downregulates-Gene": 0.9,
    "Gene-participates-Pathway": 0.8,
    "Gene-associates-Disease": 0.85,
    "Pathway-participates-Disease": 0.75,
    "Gene-regulates-Gene": 0.6,
    "Compound-resembles-Compound": 0.5,  # structural similarity
}

def detect_signals(state: ResearchState, top_k: int = 10) -> ResearchState:
    """
    Find drugs with unexplored connections to the disease via knowledge graph paths.
    """
    if not state.get("disease_node_id"):
        # No graph node found — return empty candidates
        return {**state, "candidates": []}
    
    graph = get_graph()
    disease_node = state["disease_node_id"]
    
    # Get all Compound nodes
    all_drugs = [
        (node, data) for node, data in graph.nodes(data=True)
        if data.get("kind") == "Compound"
    ]
    
    # Get already-indicated drugs (to exclude)
    excluded = get_indicated_drugs(graph, disease_node)
    
    candidates = []
    
    for drug_node, drug_data in all_drugs:
        if drug_node in excluded:
            continue
        
        # Find paths up to 4 hops
        try:
            paths = list(nx.all_simple_paths(
                graph, drug_node, disease_node, cutoff=4
            ))
        except nx.NetworkXNoPath:
            continue
        
        if not paths:
            continue
        
        # Score the drug based on its paths
        score = score_drug_paths(graph, paths)
        
        if score > 0:
            candidates.append({
                "drug_name": drug_data.get("name"),
                "drug_node_id": drug_node,
                "drug_id": drug_data.get("identifier"),  # DrugBank ID
                "score": score,
                "paths": [path_to_readable(graph, p) for p in paths[:5]],  # top 5 paths
                "path_count": len(paths)
            })
    
    # Sort and return top K
    candidates.sort(key=lambda x: x["score"], reverse=True)
    
    return {**state, "candidates": candidates[:top_k]}


def score_drug_paths(graph: nx.Graph, paths: list) -> float:
    """
    Score a drug based on the quality and diversity of its paths to the disease.
    Rewards: more paths, shorter paths, diverse path types, high-confidence edges.
    """
    if not paths:
        return 0.0
    
    total_score = 0.0
    seen_path_types = set()
    
    for path in paths:
        path_score = 1.0
        path_type_key = []
        
        for i in range(len(path) - 1):
            edge_data = graph.edges[path[i], path[i+1]]
            edge_type = edge_data.get("kind", "unknown")
            weight = PATH_TYPE_WEIGHTS.get(edge_type, 0.3)
            path_score *= weight
            path_type_key.append(edge_type)
        
        # Length penalty
        path_score *= (1 / len(path)) 
        
        # Diversity bonus — new path type combinations score higher
        type_key = tuple(path_type_key)
        if type_key not in seen_path_types:
            path_score *= 1.2
            seen_path_types.add(type_key)
        
        total_score += path_score
    
    return total_score


def path_to_readable(graph: nx.Graph, path: list) -> str:
    """Convert a node path to a human-readable string with edge types."""
    parts = []
    for i, node in enumerate(path):
        node_data = graph.nodes[node]
        parts.append(f"{node_data.get('name', node)} ({node_data.get('kind', '?')})")
        if i < len(path) - 1:
            edge_data = graph.edges[path[i], path[i+1]]
            parts.append(f"--[{edge_data.get('kind', '?')}]-->")
    return " ".join(parts)


def get_indicated_drugs(graph: nx.Graph, disease_node: str) -> set:
    """Get all drugs already indicated or palliating this disease."""
    excluded = set()
    for drug, disease, edge_data in graph.edges(data=True):
        if disease == disease_node and edge_data.get("kind") in [
            "Compound-treats-Disease", "Compound-palliates-Disease"
        ]:
            excluded.add(drug)
    return excluded
```

---

## Node 3: Evidence Gathering (`gather_evidence`)

```python
# pipeline/evidence.py

import asyncio
from .pubmed import search_pubmed
from .trials import search_trials
from .fda import get_drug_label, query_faers
from .drugbank import get_drugbank_info

async def gather_evidence_for_candidate(candidate: dict, disease_name: str) -> dict:
    """Gather all evidence for a single candidate — runs API calls in parallel."""
    drug_name = candidate["drug_name"]
    drug_id = candidate["drug_id"]
    
    # Fire all requests simultaneously
    results = await asyncio.gather(
        search_pubmed(drug_name, disease_name, max_results=10),
        search_trials(drug_name, disease_name),
        get_drug_label(drug_name),
        query_faers(drug_name),
        get_drugbank_info(drug_id),
        return_exceptions=True  # Don't fail if one source fails
    )
    
    pubmed, trials, fda_label, faers, drugbank = results
    
    return {
        **candidate,
        "evidence": {
            "pubmed": pubmed if not isinstance(pubmed, Exception) else [],
            "trials": trials if not isinstance(trials, Exception) else [],
            "fda_label": fda_label if not isinstance(fda_label, Exception) else None,
            "faers": faers if not isinstance(faers, Exception) else [],
            "drugbank": drugbank if not isinstance(drugbank, Exception) else None,
        }
    }


def gather_evidence(state: ResearchState) -> ResearchState:
    """Gather evidence for all candidates in parallel."""
    candidates = state.get("candidates", [])
    disease_name = state["disease_name"]
    
    if not candidates:
        return {**state, "evidence_bundles": []}
    
    # Run all candidates in parallel
    bundles = asyncio.run(
        asyncio.gather(*[
            gather_evidence_for_candidate(c, disease_name) 
            for c in candidates
        ])
    )
    
    return {**state, "evidence_bundles": list(bundles)}
```

---

## Node 4: Reasoning Agent (`pipeline/reasoning.py`)

```python
# pipeline/reasoning.py

import anthropic
from pydantic import BaseModel
from datetime import datetime

client = anthropic.Anthropic()

SYSTEM_PROMPT = """You are an expert biomedical researcher specializing in drug repurposing. 
Your task is to evaluate whether an existing drug might be effective for a disease it was 
not originally designed to treat.

You will be given:
1. A target disease and its characteristics
2. A candidate drug and its known mechanism of action
3. Knowledge graph paths connecting the drug to the disease
4. Supporting evidence from literature, clinical trials, and regulatory data

Your analysis must be:
- Scientifically rigorous: ground reasoning in established biology
- Honest about uncertainty: clearly distinguish strong evidence from speculation  
- Practically oriented: consider what validation would look like
- Balanced: actively look for and report contradicting evidence

Output a structured analysis in the exact JSON format specified. Do not invent citations.
If evidence is absent, say so — absence of evidence is useful information."""

def build_reasoning_prompt(candidate: dict, disease_name: str, disease_description: str) -> str:
    drug_name = candidate["drug_name"]
    evidence = candidate.get("evidence", {})
    
    # Summarize evidence
    pubmed_summary = format_pubmed(evidence.get("pubmed", []))
    trial_summary = format_trials(evidence.get("trials", []))
    fda_mechanism = extract_mechanism(evidence.get("fda_label"))
    graph_paths = "\n".join(candidate.get("paths", []))
    
    return f"""
## Disease: {disease_name}
{disease_description or "No description available."}

## Candidate Drug: {drug_name}
**Mechanism of Action (FDA Label):** {fda_mechanism or "Not available"}
**Graph Connection Score:** {candidate.get('score', 0):.3f}
**Number of connecting paths:** {candidate.get('path_count', 0)}

## Knowledge Graph Paths
These paths show how {drug_name} and {disease_name} are connected 
through shared biological entities:
{graph_paths or "No graph paths found."}

## Literature Evidence
{pubmed_summary or "No relevant literature found."}

## Clinical Trial History
{trial_summary or "No trials found for this drug-disease combination."}

---

Please analyze whether {drug_name} might be repurposed for {disease_name}.

Respond ONLY with a valid JSON object matching this exact schema:
{{
  "proposed_mechanism": "string — plain English explanation of HOW the drug might work",
  "mechanistic_pathway": ["step 1", "step 2", "step 3"],
  "biological_plausibility": "string — assessment of how well the biology holds together",
  "supporting_evidence": [
    {{"source": "string", "description": "string", "strength": "strong|moderate|weak"}}
  ],
  "contradicting_evidence": [
    {{"source": "string", "description": "string"}}
  ],
  "evidence_gaps": ["string"],
  "confidence_score": 0.0,
  "confidence_reasoning": "string — explicit reasoning for the score",
  "novelty_assessment": "string — has this been proposed/tested before?",
  "suggested_validation": "string — what experiment would test this hypothesis",
  "estimated_validation_cost": "string — rough order of magnitude",
  "reasoning_chain": "string — your full step-by-step reasoning before concluding"
}}
"""


def reason_and_hypothesize(state: ResearchState) -> ResearchState:
    """Run the LLM reasoning step for each candidate."""
    bundles = state.get("evidence_bundles", [])
    disease_name = state["disease_name"]
    disease_description = state.get("disease_description", "")
    
    hypotheses = []
    reasoning_chains = []
    
    for bundle in bundles:
        prompt = build_reasoning_prompt(bundle, disease_name, disease_description)
        
        try:
            response = client.messages.create(
                model="claude-sonnet-4-6",
                max_tokens=4096,
                system=SYSTEM_PROMPT,
                messages=[{"role": "user", "content": prompt}]
            )
            
            raw_text = response.content[0].text
            hypothesis_data = parse_hypothesis_json(raw_text, bundle, disease_name)
            
            hypotheses.append(hypothesis_data)
            reasoning_chains.append(hypothesis_data.get("reasoning_chain", ""))
            
        except Exception as e:
            state["errors"].append(f"Reasoning failed for {bundle['drug_name']}: {str(e)}")
            continue
    
    return {
        **state,
        "hypotheses": hypotheses,
        "reasoning_chains": reasoning_chains
    }
```

---

## Node 5: Scoring and Storage (`pipeline/scoring.py`)

```python
# pipeline/scoring.py

from storage.db import save_hypothesis
import uuid
from datetime import datetime

SCORING_WEIGHTS = {
    "mechanistic_plausibility": 0.35,
    "evidence_strength": 0.25,
    "novelty": 0.20,
    "actionability": 0.20
}

def compute_final_score(hypothesis: dict) -> float:
    """
    Combine the LLM confidence score with structural scoring dimensions.
    The LLM provides its own confidence; we weight it alongside computed dimensions.
    """
    llm_confidence = hypothesis.get("confidence_score", 0.5)
    
    # Evidence score: based on supporting vs contradicting evidence count and strength
    supporting = hypothesis.get("supporting_evidence", [])
    contradicting = hypothesis.get("contradicting_evidence", [])
    evidence_score = compute_evidence_score(supporting, contradicting)
    
    # Novelty score: if no prior trials and limited literature, novelty is higher
    # (This means it's unexplored, which is valuable)
    novelty_score = hypothesis.get("novelty_score", 0.5)  # set by LLM assessment
    
    # Actionability: based on suggested validation complexity
    actionability_score = 0.7  # default; can be refined later
    
    weighted_score = (
        llm_confidence * 0.40 +
        evidence_score * 0.25 +
        novelty_score * 0.20 +
        actionability_score * 0.15
    )
    
    return round(min(max(weighted_score, 0.0), 1.0), 3)


def score_and_store(state: ResearchState) -> ResearchState:
    """Apply final scoring and write to hypothesis database."""
    hypotheses = state.get("hypotheses", [])
    bundles = state.get("evidence_bundles", [])
    published_ids = []
    
    for i, hypothesis in enumerate(hypotheses):
        bundle = bundles[i] if i < len(bundles) else {}
        
        final_score = compute_final_score(hypothesis)
        
        # Build the full hypothesis record
        record = {
            "id": str(uuid.uuid4()),
            "drug_name": bundle.get("drug_name"),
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
            "suggested_validation": hypothesis.get("suggested_validation"),
            "estimated_validation_cost": hypothesis.get("estimated_validation_cost"),
            "graph_paths": bundle.get("paths"),
            "pubmed_ids": extract_pubmed_ids(bundle),
            "trial_ids": extract_trial_ids(bundle),
            "reasoning_chain": hypothesis.get("reasoning_chain"),
            "status": "published",
            "generated_at": datetime.utcnow().isoformat(),
            "model_version": "claude-sonnet-4-6",
            "pipeline_version": "0.1.0",
            "run_id": state["run_id"]
        }
        
        save_hypothesis(record)
        published_ids.append(record["id"])
    
    return {
        **state,
        "published_ids": published_ids,
        "completed_at": datetime.utcnow().isoformat()
    }
```

---

## API Clients

### PubMed Client

```python
# pipeline/pubmed.py

from Bio import Entrez
import os

Entrez.email = os.getenv("NCBI_EMAIL", "research@hiddencures.org")
Entrez.api_key = os.getenv("NCBI_API_KEY")  # optional, increases rate limit

async def search_pubmed(drug: str, disease: str, max_results: int = 10) -> list:
    """Search PubMed for papers co-mentioning drug and disease."""
    query = f'"{drug}"[Title/Abstract] AND "{disease}"[Title/Abstract]'
    
    search_handle = Entrez.esearch(db="pubmed", term=query, retmax=max_results)
    search_results = Entrez.read(search_handle)
    pmids = search_results["IdList"]
    
    if not pmids:
        return []
    
    fetch_handle = Entrez.efetch(
        db="pubmed", id=",".join(pmids), 
        rettype="abstract", retmode="xml"
    )
    records = Entrez.read(fetch_handle)
    
    abstracts = []
    for record in records.get("PubmedArticle", []):
        article = record["MedlineCitation"]["Article"]
        abstract_text = ""
        if "Abstract" in article:
            abstract_text = " ".join(article["Abstract"]["AbstractText"])
        
        abstracts.append({
            "pmid": str(record["MedlineCitation"]["PMID"]),
            "title": str(article.get("ArticleTitle", "")),
            "abstract": abstract_text,
            "year": extract_year(article),
            "url": f"https://pubmed.ncbi.nlm.nih.gov/{record['MedlineCitation']['PMID']}/"
        })
    
    return abstracts
```

### ClinicalTrials Client

```python
# pipeline/trials.py

import httpx

async def search_trials(drug: str, disease: str) -> list:
    """Search ClinicalTrials.gov for this drug-disease combination."""
    params = {
        "query.intr": drug,
        "query.cond": disease,
        "fields": "NCTId,BriefTitle,OverallStatus,StartDate,CompletionDate,WhyStopped,Phase",
        "format": "json",
        "pageSize": 20
    }
    
    async with httpx.AsyncClient() as client:
        response = await client.get(
            "https://clinicaltrials.gov/api/v2/studies",
            params=params,
            timeout=10.0
        )
        response.raise_for_status()
        data = response.json()
    
    trials = []
    for study in data.get("studies", []):
        proto = study.get("protocolSection", {})
        id_module = proto.get("identificationModule", {})
        status_module = proto.get("statusModule", {})
        design_module = proto.get("designModule", {})
        
        trials.append({
            "nct_id": id_module.get("nctId"),
            "title": id_module.get("briefTitle"),
            "status": status_module.get("overallStatus"),
            "why_stopped": status_module.get("whyStopped"),
            "phase": design_module.get("phases", []),
            "url": f"https://clinicaltrials.gov/study/{id_module.get('nctId')}"
        })
    
    return trials
```

---

## Running the Pipeline

```python
# pipeline/run.py — CLI entry point

import argparse
import uuid
from datetime import datetime
from agents.orchestrator import build_pipeline

def main():
    parser = argparse.ArgumentParser(description="Run HiddenCures repurposing pipeline")
    parser.add_argument("--disease", required=True, help="Disease name to investigate")
    parser.add_argument("--top-k", type=int, default=10, help="Number of candidates")
    args = parser.parse_args()
    
    pipeline = build_pipeline()
    
    initial_state = {
        "disease_name": args.disease,
        "run_id": str(uuid.uuid4()),
        "errors": [],
        "started_at": datetime.utcnow().isoformat()
    }
    
    print(f"🔬 Starting investigation: {args.disease}")
    print(f"Run ID: {initial_state['run_id']}\n")
    
    result = pipeline.invoke(initial_state)
    
    print(f"\n✅ Complete. Published {len(result.get('published_ids', []))} hypotheses.")
    if result.get("errors"):
        print(f"⚠️  Errors encountered: {result['errors']}")

if __name__ == "__main__":
    main()
```

Usage:
```bash
python -m pipeline.run --disease "glioblastoma"
python -m pipeline.run --disease "amyotrophic lateral sclerosis" --top-k 15
python -m pipeline.run --disease "Duchenne muscular dystrophy"
```

---

## Known Limitations & Planned Improvements

### Reasoning Layer Token Usage
The current single-call reasoning architecture sends all candidates to the
primary model (Sonnet/Opus) for full deep reasoning, requiring up to 16,384
output tokens per candidate. A two-call pre-filter architecture (see ROADMAP.md
Phase 2) will significantly reduce costs at scale without affecting output quality.

### Drug Synonym and Related Compound Resolution
Evidence gathering currently queries only the canonical Hetionet drug name.
Synonyms and pharmacologically related compounds (e.g. Naloxone/Naltrexone)
are not automatically resolved before evidence gathering, which can cause
underscoring of valid hypotheses. See ROADMAP.md Phase 2 for the planned fix.
