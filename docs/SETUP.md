# Setup Guide — OpenCures AI

Complete guide to getting OpenCures AI running locally for development.

---

## Prerequisites

- Python 3.11 or higher
- Git
- An Anthropic API key (get one at https://console.anthropic.com)
- 2GB free disk space (for Hetionet data)
- 4GB RAM minimum (8GB recommended for larger graph operations)

---

## 1. Clone and Environment Setup

```bash
# Clone the repository
git clone https://github.com/your-org/opencures-ai.git
cd opencures-ai

# Create a virtual environment
python -m venv venv

# Activate it
source venv/bin/activate          # macOS / Linux
venv\Scripts\activate             # Windows

# Install dependencies
pip install -r requirements.txt
```

---

## 2. Environment Variables

```bash
# Copy the example environment file
cp .env.example .env
```

Open `.env` and fill in:

```bash
# Required
ANTHROPIC_API_KEY=your_key_here

# Recommended (increases PubMed rate limits)
NCBI_EMAIL=your@email.com
NCBI_API_KEY=your_ncbi_key_here   # Free at: https://www.ncbi.nlm.nih.gov/account/

# Optional (increases OpenFDA rate limits)
FDA_API_KEY=your_fda_key_here     # Free at: https://open.fda.gov/apis/authentication/

# Database
DATABASE_URL=sqlite:///data/hypotheses.db

# Pipeline settings
TOP_K_CANDIDATES=10
MAX_PUBMED_RESULTS=10
LOG_LEVEL=INFO
```

---

## 3. Download Data

```bash
# Download and prepare Hetionet knowledge graph
python scripts/download_data.py

# This will:
# - Download hetionet-v1.0.json.bz2 (~50MB compressed)
# - Decompress to data/hetionet/hetionet-v1.0.json (~200MB)
# - Run basic validation checks
# - Report node and edge counts

# Expected output:
# ✓ Downloaded hetionet-v1.0.json.bz2
# ✓ Decompressed: hetionet-v1.0.json (203MB)
# ✓ Validation: 47,031 nodes, 2,250,197 edges
# ✓ Node types: Disease (137), Compound (1552), Gene (20945), ...
# Ready.
```

---

## 4. Initialize Database

```bash
python scripts/init_db.py

# Expected output:
# ✓ Created database at data/hypotheses.db
# ✓ Tables initialized: hypotheses, evidence, runs
# Ready.
```

---

## 5. Run Your First Investigation

```bash
# Test with a single disease
python -m pipeline.run --disease "glioblastoma"

# Expected flow:
# 🔬 Starting investigation: glioblastoma
# Run ID: 3f4a2b1c-...
# 
# [1/5] Loading disease context...
#       ✓ Found: glioblastoma multiforme (DOID:3073)
#
# [2/5] Detecting signals in knowledge graph...
#       ✓ Found 847 candidate drugs
#       ✓ Filtered 12 already-indicated drugs
#       ✓ Top 10 candidates by graph score
#
# [3/5] Gathering evidence (parallel)...
#       ✓ PubMed: queried 10 drug-disease pairs
#       ✓ ClinicalTrials: queried 10 pairs
#       ✓ FDA labels: retrieved 9/10
#
# [4/5] Running reasoning agent (10 hypotheses)...
#       ✓ Processed: ibuprofen → glioblastoma
#       ✓ Processed: metformin → glioblastoma
#       ... (8 more)
#
# [5/5] Scoring and storing...
#       ✓ Saved 10 hypotheses to database
#
# ✅ Complete. Published 10 hypotheses.
# View results: streamlit run app/streamlit_app.py
```

---

## 6. Launch the UI

```bash
streamlit run app/streamlit_app.py

# Opens at: http://localhost:8501
```

---

## 7. Verify the Pipeline is Working

Run the built-in validation suite to check that known repurposing signals are being detected:

```bash
python scripts/validate_pipeline.py

# This tests known repurposing cases:
# Testing: metformin → colorectal cancer     ... ✓ (signal detected, score: 0.73)
# Testing: sildenafil → pulmonary hypertension ... ✓ (already indicated — correctly excluded)  
# Testing: aspirin → colorectal cancer       ... ✓ (signal detected, score: 0.68)
# 
# Validation: 2/2 novel repurposing signals detected
# Pipeline is working correctly.
```

---

## Development Workflow in Cursor

### Recommended Cursor Settings

Add this to your `.cursorrules` file at the project root:

```
This is OpenCures AI — an open-source agentic pipeline for drug repurposing research.

Key conventions:
- All pipeline nodes must accept and return ResearchState (TypedDict)
- All external API calls must be async and handle exceptions gracefully
- Pydantic models for all structured data
- Never commit API keys (check .env.example for pattern)
- Add type hints to all functions
- Write docstrings for all public functions

Data patterns:
- Drug identifiers: use DrugBank IDs (DB00000 format) as canonical
- Disease identifiers: use DOID (Disease Ontology) as canonical  
- Genes: use Entrez Gene IDs as canonical
- All timestamps: UTC, ISO 8601 format

Testing:
- Test files in tests/ directory
- Use pytest
- Mock all external API calls in unit tests
- Integration tests can make real API calls but should be marked @pytest.mark.integration
```

### Running Tests

```bash
# Unit tests (fast, no API calls)
pytest tests/unit/ -v

# Integration tests (makes real API calls)
pytest tests/integration/ -v -m integration

# All tests
pytest -v
```

### Code Style

```bash
# Format code
black .

# Lint
ruff check .

# Type check
mypy pipeline/ agents/ storage/
```

---

## Troubleshooting

**"Disease not found in knowledge graph"**
The disease name needs to match Hetionet's naming convention. Try:
```bash
python scripts/search_diseases.py "your disease term"
# Lists matching disease nodes in the graph
```

**"Rate limit exceeded" from PubMed**
Add your NCBI_EMAIL and NCBI_API_KEY to `.env`. The free API key increases limits from 3 to 10 requests/second.

**"anthropic.APIError" during reasoning step**
Check your ANTHROPIC_API_KEY in `.env`. Verify you have credits available at console.anthropic.com.

**Hetionet graph takes too long to load**
The first load parses a 200MB JSON file — this takes 30–60 seconds. Subsequent runs use a cached NetworkX graph object. If it's consistently slow, check that your machine has enough RAM.

**Pipeline produces low-confidence hypotheses across the board**
This can happen for rare diseases with limited literature. Try a more common disease first (glioblastoma, Alzheimer's, type 2 diabetes) to verify the pipeline is working, then return to the rare disease.

---

## Project Structure Reference

```
opencures-ai/
├── README.md
├── requirements.txt
├── .env.example
├── .cursorrules
├── pytest.ini
│
├── data/
│   ├── hetionet/           # Downloaded graph data
│   └── cache/              # API response cache (gitignored)
│
├── pipeline/
│   ├── __init__.py
│   ├── run.py              # CLI entry point
│   ├── graph.py            # Hetionet loading and querying
│   ├── signal.py           # Signal detection / path scoring
│   ├── evidence.py         # Evidence gathering orchestration
│   ├── pubmed.py           # PubMed API client
│   ├── trials.py           # ClinicalTrials.gov API client
│   ├── fda.py              # OpenFDA API client
│   ├── drugbank.py         # DrugBank data access
│   ├── reasoning.py        # LLM reasoning agent
│   └── scoring.py          # Hypothesis scoring
│
├── agents/
│   ├── __init__.py
│   ├── state.py            # ResearchState TypedDict
│   └── orchestrator.py     # LangGraph workflow
│
├── storage/
│   ├── __init__.py
│   ├── models.py           # Data models
│   └── db.py               # Database operations
│
├── app/
│   └── streamlit_app.py    # Streamlit UI
│
├── scripts/
│   ├── download_data.py    # Data download utility
│   ├── init_db.py          # Database initialization
│   ├── search_diseases.py  # Disease name search utility
│   └── validate_pipeline.py # Pipeline validation suite
│
├── tests/
│   ├── unit/
│   │   ├── test_graph.py
│   │   ├── test_signal.py
│   │   └── test_scoring.py
│   └── integration/
│       ├── test_pubmed.py
│       └── test_pipeline_e2e.py
│
└── docs/
    ├── VISION.md
    ├── ARCHITECTURE.md
    ├── DATA_SOURCES.md
    ├── PIPELINE.md
    ├── ROADMAP.md
    ├── CONTRIBUTING.md
    ├── ETHICS.md
    └── SETUP.md             # This file
```
