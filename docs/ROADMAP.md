# Roadmap — OpenCures AI

Development phases from proof of concept to a sustainable public research platform.

---

## Phase 0 — Foundation (Weeks 1–2)

The goal of Phase 0 is a working local pipeline that can take a disease name and produce at least one reasoned hypothesis with evidence. No UI, no database, no hosting. Just the core loop working end-to-end.

**Deliverables:**

- [x] Repository initialized with folder structure and MIT license
- [x] `requirements.txt` with all dependencies pinned
- [x] `.env.example` with all required environment variables documented
- [x] Hetionet data download script (`scripts/download_data.py`)
- [x] Graph loader with fuzzy disease name matching (`pipeline/graph.py`)
- [x] Basic path finding and scoring (`pipeline/signal.py`)
- [x] PubMed API client (`pipeline/pubmed.py`)
- [x] ClinicalTrials.gov API client (`pipeline/trials.py`)
- [x] OpenFDA API client (`pipeline/fda.py`)
- [x] LangGraph orchestration scaffold (`agents/orchestrator.py`)
- [x] Claude-powered reasoning agent with structured output (`pipeline/reasoning.py`)
- [x] CLI runner (`pipeline/run.py`)
- [x] First successful end-to-end run on a test disease
- [ ] README with setup instructions

**Success criterion:** Running `python -m pipeline.run --disease "glioblastoma"` produces at least 3 hypothesis JSON objects with proposed mechanisms, evidence summaries, and confidence scores.

**Sanity check diseases to test with (known repurposing examples to validate output quality):**
- Metformin for cancer (should appear as a signal for multiple cancer types)
- Aspirin for colorectal cancer prevention (established signal)
- Sildenafil for pulmonary hypertension (known repurposing success)

If the pipeline surfaces these known repurposings with reasonable scores, it's working.

---

## Phase 1 — Proof of Concept (Weeks 3–4)

Extend the pipeline with persistent storage and a basic UI. This is the first shareable version.

**Deliverables:**

- [x] SQLite hypothesis database with schema (`storage/db.py`, `storage/models.py`)
- [ ] Hypothesis deduplication (don't re-run already-investigated pairs)
- [ ] Streamlit UI with two views:
  - Research interface: enter a disease, run the pipeline, view results
  - Hypothesis browser: browse and filter the stored hypothesis database
- [x] Hypothesis detail page with full evidence and reasoning chain
- [x] Basic scoring integration (confidence, novelty, actionability dimensions)
- [x] Error handling and logging throughout the pipeline
- [ ] GitHub repository made public
- [ ] `CONTRIBUTING.md` and `ETHICS.md` added
- [ ] Open Collective page created

**Success criterion:** A shareable Streamlit URL where someone can browse 10+ hypotheses across 3+ diseases. The hypotheses are plausible enough that a domain scientist would find them interesting rather than obviously wrong.

---

## Phase 2 — Depth and Quality (Weeks 5–8)

Improve signal quality, add more data sources, and begin building scientific credibility.

**Deliverables:**

- [ ] PrimeKG integration as supplementary graph (cross-validates Hetionet signals)
- [ ] DrugBank data integration for richer drug target information
- [ ] ChEMBL bioactivity data integration (quantitative binding evidence)
- [ ] FAERS mining for unexpected positive signals
- [ ] Reactome pathway context enrichment
- [ ] Improved path scoring with literature-derived edge weights
- [ ] Batch disease processing (run 50+ diseases sequentially)
- [ ] Hypothesis versioning (hypotheses can be updated when new evidence emerges)
- [ ] Expert review flagging system (high-confidence hypotheses flagged for human review)
- [ ] **Two-call reasoning architecture for cost efficiency**
      Currently all candidates receive a full Sonnet/Opus reasoning call regardless
      of quality. Add a Haiku pre-filter step before the main reasoning agent:

      Call 1 — Haiku pre-filter (cheap, ~$0.01/candidate):
      Send all top-K candidates with a minimal prompt: "Does this drug have any
      plausible biological connection to this disease? Reply with yes/no and one
      sentence of reasoning." Filter down to top 3-4 survivors.

      Call 2 — Sonnet/Opus deep reasoning (expensive, ~$0.10-0.20/candidate):
      Send only pre-filtered candidates for full 16k token reasoning treatment.

      Expected savings: 60-70% reduction in reasoning layer API costs with minimal
      impact on hypothesis quality — candidates filtered by Haiku are typically
      low-plausibility connections (e.g. laxatives appearing via dense graph
      connections) that Sonnet would score low anyway.

      Implementation notes:
      - Add pipeline/prefilter.py with Haiku call and simple yes/no parser
      - Add --skip-prefilter flag to pipeline/run.py for testing/debugging
      - Log pre-filter decisions so filtered candidates are visible and auditable
      - Pre-filter results should NOT be cached — they are cheap enough to rerun
- [ ] **Drug Synonym and Related Compound Resolution**

      **Problem:** The knowledge graph stores drugs under a single canonical name
      (e.g. "Naloxone") but the strongest clinical evidence may exist under a related
      compound (e.g. "Naltrexone"). The reasoning agent currently receives an incomplete
      evidence bundle because evidence gathering only queries the canonical drug name.
      This causes valid hypotheses to be underscored — the Naloxone → Crohn's disease
      hypothesis scored 0.38 when the correct score accounting for naltrexone evidence
      would be 0.55–0.65.

      **The fix must happen BEFORE evidence gathering**, not during reasoning. The
      reasoning agent should receive a complete evidence bundle covering all synonyms
      and related compounds, not discover gaps mid-reasoning.

      **Correct pipeline flow after this sprint:**
      ```
      Signal Detection
           ↓
      [NEW] Synonym & Related Compound Resolution
           ↓
      Evidence Gathering (queries ALL synonyms and related compounds)
           ↓
      Reasoning Agent (receives complete evidence bundle)
      ```

      **Implementation — two complementary approaches:**

      **Approach 1 — Hetionet graph traversal (implement first, free):**
      - After signal detection identifies a candidate drug, query the knowledge graph
        for all compounds connected via `Compound-resembles-Compound` edges
      - Include first-degree resemblance only (direct edges, not transitive)
      - Add these related compounds to the candidate's evidence query list
      - Store them in the evidence bundle under a `related_compounds` field so the
        reasoning agent knows they are related but distinct
      - Validate this works by checking Naloxone → should surface Naltrexone via
        resembles edge. If the edge exists in Hetionet, this is essentially free.

      **Approach 2 — RxNorm API integration (implement second, authoritative):**
      - RxNorm is NIH's gold standard drug name normalization API. Free, no auth required.
      - API endpoint: `https://rxnav.nlm.nih.gov/REST/rxcui.json?name={drug_name}`
      - For each candidate drug:
        1. Resolve to RxNorm CUI (concept unique identifier)
        2. Query related concepts: `https://rxnav.nlm.nih.gov/REST/rxcui/{cui}/related.json`
        3. Pull synonyms, brand names, related substances, and prodrug relationships
        4. Add all resolved names to the evidence gathering query list
      - Also use RxNorm for drug name normalization upstream — resolving
        "Acetylsalicylic acid" → "Aspirin" and vice versa before querying PubMed
        and ClinicalTrials.gov will significantly improve evidence retrieval recall
      - DrugBank cross-references should also be explored as a supplementary source
        for prodrug and metabolite relationships (e.g. codeine → morphine)

      **New data structure for evidence bundles:**
      ```python
      @dataclass
      class CandidateWithSynonyms:
          canonical_name: str          # Hetionet name e.g. "Naloxone"
          drug_id: str                 # DrugBank ID
          synonyms: list[str]          # e.g. ["Narcan", "Naloxone HCl"]
          related_compounds: list[str] # e.g. ["Naltrexone", "Methylnaltrexone"]
          relationship_source: str     # "hetionet_resembles" | "rxnorm" | "drugbank"
          relationship_type: str       # "structural_analog" | "prodrug" | "metabolite"
      ```

      **Evidence gathering update:**
      - PubMed: query for canonical name AND each related compound separately,
        deduplicate by PMID, tag each result with which compound name retrieved it
      - ClinicalTrials.gov: same approach — search for all synonyms, deduplicate by NCT ID
      - FDA label: retrieve for canonical name, fall back to related compounds if not found
      - Cap total evidence at reasonable limits to avoid token explosion
        (e.g. max 15 PubMed papers total across all synonyms combined)

      **Validation case:**
      Re-run `python -m pipeline.run --disease "Crohn's disease" --top-k 5` after
      implementation. The Naloxone hypothesis should:
      - Show Naltrexone trials (NCT00715117, NCT00663117) in supporting evidence
        tagged as "evidence from related compound: Naltrexone"
      - Score 0.55–0.65 confidence rather than 0.38
      - Explicitly state in the mechanism that the clinical evidence is from
        naltrexone at low doses, not standard naloxone dosing

      **Note on reasoning agent prompt:**
      Add a section to the evidence bundle prompt template that lists related
      compounds and their relationship type, so the reasoning agent can correctly
      attribute evidence to the right compound and flag dose/formulation distinctions.
- [ ] Automated weekly pipeline runs via GitHub Actions
- [ ] Basic public API endpoint (FastAPI) for programmatic hypothesis access

**Success criterion:** Pipeline processes 50 diseases and produces a hypothesis database large enough to start attracting researcher interest. At least one hypothesis sparks a conversation with a domain scientist.

---

## Phase 3 — Public Platform (Months 3–5)

Transform the proof of concept into a proper public research platform.

**Deliverables:**

- [ ] Public website (Next.js) replacing Streamlit
  - Disease search and browsing
  - Individual hypothesis pages (shareable URLs, good for linking)
  - Evidence detail views with links to source papers and trials
  - RSS feed for new hypotheses
  - Donation integration
- [ ] Hypothesis database public API with documentation
- [ ] Scientific methodology paper (preprint) describing the approach
- [ ] Community review interface (researchers can comment on hypotheses)
- [ ] Email notifications for researchers who want alerts on specific disease areas
- [ ] Compute cost transparency dashboard (showing donation → pipeline runs relationship)
- [ ] First disease focus area selected (e.g., rare cancers or neurodegeneration)

**Success criterion:** At least 200 published hypotheses. A measurable number of downloads of hypothesis data by researchers. Media or community attention from the rare disease or open science community.

---

## Phase 4 — Scientific Validation Loop (Months 6–12)

Build feedback mechanisms so the pipeline learns from which hypotheses get investigated and what happens.

**Deliverables:**

- [ ] Hypothesis tracking system (researchers can register that they're investigating a lead)
- [ ] Outcome reporting (researchers can report validation results)
- [ ] Feedback integration into scoring (hypotheses with positive early signals get boosted)
- [ ] Population-level EHR signal analysis (UK Biobank or All of Us access)
- [ ] Molecular docking integration (AlphaFold + docking for structural validation of binding hypotheses)
- [ ] Collaboration with academic lab or rare disease foundation for formal validation
- [ ] First peer-reviewed publication or high-profile preprint of pipeline methodology

**Success criterion:** At least one hypothesis from the pipeline has been formally investigated by an external lab or foundation. Results (positive or negative) are published.

---

## Phase 5 — Scale and Sustainability (Year 2)

Expand coverage and build toward long-term organizational sustainability.

**Deliverables:**

- [ ] Automated disease prioritization (focus compute on diseases with highest unmet need)
- [ ] Rare disease organization partnerships (formal relationships with patient foundations)
- [ ] Grant funding for compute (NIH supplement grants, rare disease foundations)
- [ ] Expanded disease coverage (500+ diseases processed)
- [ ] Community-contributed disease focus areas (donors can vote on or suggest disease priorities)
- [ ] Organizational structure review (formal nonprofit if warranted by scale)

**Success criterion:** Pipeline is self-sustaining through a combination of donations and grants. The hypothesis database is a recognized resource in the rare disease and translational research community.

---

## Continuous / Ongoing

These activities run in parallel with all phases:

- Weekly automated pipeline runs covering priority diseases
- Monthly hypothesis publication digest (email newsletter to subscribers)
- Quarterly methodology review and improvement
- Continuous dependency and security updates
- Responsive to community feedback and hypothesis quality reports

---

## Technical Debt Checkpoints

Built into the roadmap at natural inflection points:

**After Phase 1:** Review SQLite vs PostgreSQL decision. Review LangGraph version and update if needed.

**After Phase 2:** Evaluate Neo4j migration for knowledge graph. Benchmark query performance.

**After Phase 3:** Architecture review for scale. Is a single VM still appropriate? Consider containerization.

---

## What We're Not Building (Scope Boundaries)

To maintain focus:

- We are **not** building a clinical trial matching platform for patients
- We are **not** providing personalized medicine recommendations
- We are **not** building drug discovery tools for novel molecules
- We are **not** building anything behind a paywall or API key
- We are **not** accepting pharmaceutical company funding that could create conflicts of interest

These may be interesting adjacent projects, but they're not this project.
