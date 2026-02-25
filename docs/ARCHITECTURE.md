# Architecture — OpenCures AI

## System Overview

OpenCures AI is structured as a modular agentic pipeline. Each component is independently testable, replaceable, and improvable. The system is designed to run as a batch job (processing many diseases over time) rather than a real-time query engine, which keeps costs manageable and allows for careful human review of outputs.

```
┌─────────────────────────────────────────────────────────────────┐
│                        OPENCURES AI                              │
│                                                                  │
│  ┌─────────────┐   ┌──────────────┐   ┌────────────────────┐   │
│  │   SIGNAL    │   │   EVIDENCE   │   │     REASONING      │   │
│  │  DETECTION  │──▶│  GATHERING   │──▶│      AGENT         │   │
│  │   LAYER     │   │    LAYER     │   │      LAYER         │   │
│  └─────────────┘   └──────────────┘   └────────────────────┘   │
│         │                                        │               │
│         ▼                                        ▼               │
│  ┌─────────────┐                      ┌────────────────────┐   │
│  │  KNOWLEDGE  │                      │   HYPOTHESIS DB    │   │
│  │   GRAPHS    │                      │   + PUBLIC SITE    │   │
│  └─────────────┘                      └────────────────────┘   │
│                                                                  │
│  External Data: PubMed · ClinicalTrials · FDA · DrugBank        │
└─────────────────────────────────────────────────────────────────┘
```

---

## Component Architecture

### 1. Knowledge Graph Layer

**Purpose:** Represents the biological world as a network of entities and relationships. Drugs, genes, proteins, pathways, diseases, and biological processes are nodes. Interactions, associations, and causal relationships are edges.

**Primary data source:** Hetionet — a pre-built heterogeneous biomedical knowledge graph integrating 29 databases. Downloaded locally and loaded into NetworkX for querying.

**Secondary sources (future):** PrimeKG, SPOKE (via API), custom relationship additions from literature mining.

**Key operations:**
- Path finding between drug and disease nodes (up to 4 hops)
- Path type weighting (some relationship types are stronger signals than others)
- Filtering out already-indicated drug-disease pairs
- Subgraph extraction for evidence context

**Technology:** NetworkX (MVP), Neo4j (scale). Graph stored as nodes/edges JSON for portability.

---

### 2. Signal Detection Layer (`pipeline/signal_agent.py`)

**Purpose:** Given a disease as input, identify which drugs in the knowledge graph have meaningful, unexplored connections to that disease.

**Algorithm:**
1. Locate disease node in the knowledge graph
2. Enumerate all Compound (drug) nodes
3. For each drug, filter out drugs already indicated for this disease
4. Find all paths of length ≤ 4 connecting drug to disease
5. Score each drug based on: number of paths, path types, intermediate node confidence, and path diversity (paths through different biological mechanisms score higher)
6. Return top K candidates with their path evidence

**Path scoring heuristic (v1):**
```
score = Σ (path_type_weight × node_confidence × length_decay)

Where:
  path_type_weight — higher for mechanistic paths (e.g., drug→protein→pathway→disease)
                     lower for purely associative paths
  node_confidence  — confidence score on intermediate nodes where available
  length_decay     — 1/hop_count (shorter paths score higher)
```

**Output:** Ranked list of (drug, score, paths) tuples for the top K candidates.

---

### 3. Evidence Gathering Layer (`pipeline/evidence_agent.py`)

**Purpose:** For each candidate drug-disease pair, assemble real-world evidence from external sources. This layer runs tool calls in parallel to minimize latency.

**Tools / API clients:**

| Tool | Source | What We Extract |
|------|---------|----------------|
| `pubmed_search` | NCBI Entrez API | Papers co-mentioning drug + disease, abstracts, MeSH terms |
| `trial_search` | ClinicalTrials.gov v2 API | Any trials (completed, terminated, recruiting) for this pair |
| `fda_label` | OpenFDA API | Drug mechanism of action, pharmacodynamics from official label |
| `faers_query` | FDA FAERS API | Adverse event reports — mining for unexpected positive signals |
| `drugbank_lookup` | DrugBank Open Data | Drug targets, drug class, known interactions |

**Output:** Structured evidence bundle per candidate:
```python
@dataclass
class EvidenceBundle:
    drug_name: str
    disease_name: str
    pubmed_results: list[PubMedAbstract]
    clinical_trials: list[Trial]
    fda_label: FDALabel
    faers_signals: list[FAERSSignal]
    drugbank_data: DrugBankEntry
```

---

### 4. Reasoning Agent Layer (`agents/reasoning_agent.py`)

**Purpose:** The core LLM reasoning step. Takes the graph paths and evidence bundle and produces a structured hypothesis with mechanistic reasoning, confidence scoring, and suggested validation approach.

**LLM:** Anthropic Claude (claude-sonnet-4-6) via API. Selected for long-context scientific reasoning quality and structured output reliability.

**Prompt strategy:**
- System prompt establishes scientific reasoning standards and output schema
- User prompt assembles: disease description, drug description, graph paths (translated to natural language), evidence summaries
- Structured output enforced via Pydantic schema — the LLM must populate specific fields, preventing free-form responses that are hard to process

**Output schema:**
```python
class Hypothesis(BaseModel):
    # Identity
    hypothesis_id: str        # UUID
    drug_name: str
    drug_generic_name: str
    disease_name: str
    disease_ontology_id: str  # DOID identifier
    
    # Core reasoning
    proposed_mechanism: str           # Plain English mechanism description
    mechanistic_pathway: list[str]    # Step-by-step biological chain
    biological_plausibility: str      # Why the biology makes sense
    
    # Evidence
    supporting_evidence: list[Evidence]
    contradicting_evidence: list[Evidence]
    evidence_gaps: list[str]          # What we don't know
    
    # Scoring
    confidence_score: float           # 0.0–1.0
    confidence_reasoning: str         # Why this score was assigned
    novelty_score: float              # How unexplored is this?
    actionability_score: float        # How testable is this cheaply?
    
    # Validation
    suggested_validation: str         # What experiment would test this
    estimated_validation_cost: str    # Rough order of magnitude
    existing_trials: list[str]        # Related trial IDs if any
    
    # Metadata
    pubmed_ids: list[str]
    graph_paths: list[str]
    generated_at: datetime
    model_version: str
    pipeline_version: str
```

**Reasoning chain approach:** The agent is prompted to reason step-by-step before producing the final structured output — similar to chain-of-thought prompting. The reasoning chain is preserved and stored alongside the structured output for transparency.

---

### 5. Scoring & Validation Layer (`pipeline/scoring.py`)

**Purpose:** Apply final scoring logic, check for duplicate/near-duplicate hypotheses, flag for human review, and write to the hypothesis database.

**Scoring dimensions:**

| Dimension | Weight | Description |
|-----------|--------|-------------|
| Mechanistic plausibility | 35% | Does the biological reasoning hold up? |
| Evidence strength | 25% | Quality and quantity of supporting literature |
| Novelty | 20% | Has this been proposed/tested before? |
| Actionability | 20% | Could this be tested with modest resources? |

**Human review flagging:** Hypotheses above a confidence threshold are flagged for optional expert review before publication. In the MVP this is a manual step; later this could be a community review interface.

---

### 6. Storage Layer (`storage/`)

**MVP:** SQLite database with full hypothesis JSON storage. Simple, zero-infrastructure, queryable.

**Schema (simplified):**
```sql
CREATE TABLE hypotheses (
    id TEXT PRIMARY KEY,
    drug_name TEXT,
    disease_name TEXT,
    confidence_score REAL,
    novelty_score REAL,
    actionability_score REAL,
    hypothesis_json TEXT,   -- Full Hypothesis object as JSON
    reasoning_chain TEXT,   -- Raw LLM reasoning before structured output
    status TEXT,            -- draft | published | retracted
    created_at TIMESTAMP,
    published_at TIMESTAMP
);

CREATE TABLE evidence (
    id TEXT PRIMARY KEY,
    hypothesis_id TEXT REFERENCES hypotheses(id),
    evidence_type TEXT,  -- pubmed | trial | fda | faers | graph
    source_id TEXT,
    content TEXT,
    url TEXT
);
```

**Scale path:** PostgreSQL + pgvector for semantic search over hypotheses. Enables "find hypotheses similar to this one" functionality.

---

### 7. LangGraph Orchestration (`agents/orchestrator.py`)

The pipeline is implemented as a LangGraph stateful workflow. This provides clean state management, retry logic, and the ability to resume interrupted runs.

```
[START]
   │
   ▼
[load_disease_context]     — Resolve disease name to ontology ID, get description
   │
   ▼
[detect_signals]           — Graph path analysis, returns top K candidates
   │
   ▼
[gather_evidence]          — Parallel tool calls for all candidates simultaneously
   │
   ▼
[reason_and_hypothesize]   — LLM reasoning, one hypothesis per candidate
   │
   ▼
[score_and_deduplicate]    — Final scoring, duplicate check
   │
   ▼
[store_and_publish]        — Write to DB, update public site
   │
   ▼
[END]
```

**State object:**
```python
class ResearchState(TypedDict):
    disease_name: str
    disease_node: str
    candidates: list[tuple]        # From signal detection
    evidence_bundles: list[dict]   # From evidence gathering
    hypotheses: list[Hypothesis]   # From reasoning agent
    errors: list[str]              # Accumulated errors (non-fatal)
    run_id: str
    started_at: datetime
```

---

### 8. Application Layer (`app/`)

**MVP:** Streamlit application with two views:

*Research Interface* — Input a disease name, trigger the pipeline, view results as they stream in. Intended for developers and researchers running the pipeline locally.

*Hypothesis Browser* — Browse the published hypothesis database. Filter by disease, drug class, confidence score. Read full hypothesis detail pages with evidence and reasoning.

**Production (future):** Next.js frontend connecting to a FastAPI backend. Static hypothesis pages for SEO and shareability. RSS feed for new hypotheses. API access for researchers who want to query programmatically.

---

## Technology Stack Summary

| Layer | MVP Technology | Future/Scale |
|-------|---------------|--------------|
| Language | Python 3.11+ | Python 3.11+ |
| Agent framework | LangGraph | LangGraph |
| LLM | Anthropic Claude API | Claude + local models for cost |
| Knowledge graph | NetworkX | Neo4j |
| Graph data | Hetionet JSON | Hetionet + PrimeKG + custom |
| Storage | SQLite | PostgreSQL + pgvector |
| UI | Streamlit | Next.js |
| API | — | FastAPI |
| Deployment | Local / single VM | Kubernetes |
| CI/CD | GitHub Actions | GitHub Actions |

---

## Cost Model

The primary cost driver is LLM API calls in the reasoning layer. All other components are free or near-free.

**Estimated cost per disease investigation (10 candidates):**
- Signal detection: $0 (local computation)
- Evidence gathering: $0 (free APIs)
- Reasoning (10 × ~4K tokens): ~$0.15–0.40 at current Claude Sonnet pricing
- Storage/serving: minimal

**Monthly operating estimate (processing 50 diseases/month):**
- LLM API calls: ~$10–25
- Cloud VM for continuous operation: ~$20–50
- Storage and bandwidth: ~$5–10
- **Total: ~$35–85/month** at MVP scale

This is the entire case for the donation model. A modest community of supporters can sustain meaningful ongoing research.

---

## Security and Privacy

All data sources used are public. No patient data is processed. No personal information is collected from website visitors beyond standard anonymized analytics.

API keys (Anthropic, etc.) are stored as environment variables, never committed to the repository.

The hypothesis database is entirely public by design.
