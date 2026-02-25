# Roadmap — OpenCures AI

Development phases from proof of concept to a sustainable public research platform.

---

## Phase 0 — Foundation (Weeks 1–2)

The goal of Phase 0 is a working local pipeline that can take a disease name and produce at least one reasoned hypothesis with evidence. No UI, no database, no hosting. Just the core loop working end-to-end.

**Deliverables:**

- [ ] Repository initialized with folder structure and MIT license
- [ ] `requirements.txt` with all dependencies pinned
- [ ] `.env.example` with all required environment variables documented
- [ ] Hetionet data download script (`scripts/download_data.py`)
- [ ] Graph loader with fuzzy disease name matching (`pipeline/graph.py`)
- [ ] Basic path finding and scoring (`pipeline/signal.py`)
- [ ] PubMed API client (`pipeline/pubmed.py`)
- [ ] ClinicalTrials.gov API client (`pipeline/trials.py`)
- [ ] OpenFDA API client (`pipeline/fda.py`)
- [ ] LangGraph orchestration scaffold (`agents/orchestrator.py`)
- [ ] Claude-powered reasoning agent with structured output (`pipeline/reasoning.py`)
- [ ] CLI runner (`pipeline/run.py`)
- [ ] First successful end-to-end run on a test disease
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

- [ ] SQLite hypothesis database with schema (`storage/db.py`, `storage/models.py`)
- [ ] Hypothesis deduplication (don't re-run already-investigated pairs)
- [ ] Streamlit UI with two views:
  - Research interface: enter a disease, run the pipeline, view results
  - Hypothesis browser: browse and filter the stored hypothesis database
- [ ] Hypothesis detail page with full evidence and reasoning chain
- [ ] Basic scoring integration (confidence, novelty, actionability dimensions)
- [ ] Error handling and logging throughout the pipeline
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
