# HiddenCures — Drug Repurposing Intelligence Engine

> **Finding cures hiding in plain sight — openly, transparently, for everyone.**

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Open Collective](https://img.shields.io/badge/Open%20Collective-Support%20Us-blue)](https://opencollective.com)
[![Status: Proof of Concept](https://img.shields.io/badge/Status-Proof%20of%20Concept-orange)]()

---

## What Is This?

**HiddenCures** is an open-source agentic AI pipeline that systematically searches for drug repurposing opportunities — existing, approved, often inexpensive drugs that may be effective against diseases they were never designed to treat.

Every hypothesis the system generates is published openly. All code is open source. All findings are free to use by researchers, clinicians, patient advocates, or anyone who wants to act on them.

The only barrier to this research is compute. So we're funding it through public donations.

---

## The Core Insight

Thousands of approved drugs have known safety profiles, decades of real-world patient data, and rich molecular characterization — but were only ever studied for one or two conditions. The biological pathways they interact with often have relevance far beyond their original indication.

The problem isn't scientific. It's economic. You can't patent an old generic, so no pharmaceutical company will spend hundreds of millions to discover that a $4/month pill treats a devastating rare disease.

AI changes the economics. Generating a credible, evidence-backed hypothesis costs a fraction of a clinical trial. If we lower the cost of hypothesis generation to near zero and publish everything openly, we dramatically increase the chance that the right researcher, clinician, or foundation sees a lead and acts on it.

---

## How It Works

```
Input: Disease Name
       ↓
[Signal Detection] — knowledge graph path analysis across Hetionet/PrimeKG
       ↓
[Evidence Gathering] — parallel queries to PubMed, ClinicalTrials.gov, FDA
       ↓
[Reasoning Agent] — LLM builds mechanistic hypothesis with structured output
       ↓
[Scoring & Storage] — confidence scoring, stored in hypothesis database
       ↓
Output: Ranked hypotheses published to public website
```

Full architecture details: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)

---

## Project Documents

| Document | Description |
|----------|-------------|
| [VISION.md](docs/VISION.md) | Mission, values, and long-term goals |
| [ARCHITECTURE.md](docs/ARCHITECTURE.md) | Technical architecture and system design |
| [DATA_SOURCES.md](docs/DATA_SOURCES.md) | Open datasets and APIs used |
| [PIPELINE.md](docs/PIPELINE.md) | Detailed pipeline and agent design |
| [ROADMAP.md](docs/ROADMAP.md) | Development phases and milestones |
| [CONTRIBUTING.md](docs/CONTRIBUTING.md) | How to contribute code, expertise, or funding |
| [ETHICS.md](docs/ETHICS.md) | Responsible AI guidelines and limitations |
| [SETUP.md](docs/SETUP.md) | Local development setup guide |

---

## Quick Start

```bash
# Clone the repo
git clone https://github.com/your-org/hiddencures-ai.git
cd hiddencures-ai

# Set up environment
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
pip install -r requirements.txt

# Configure environment variables
cp .env.example .env
# Add your Anthropic API key to .env

# Download Hetionet data
python scripts/download_data.py

# Run the pipeline on a disease
python -m pipeline.run --disease "glioblastoma"

# Launch the UI
streamlit run app/streamlit_app.py
```

---

## ⚠️ Important Disclaimer

**HiddenCures generates computational research hypotheses for evaluation by qualified scientists and medical professionals. These outputs are NOT medical advice and should NOT be used to make clinical decisions. All hypotheses require rigorous experimental validation before any clinical application.**

---

## Support This Project

This project runs on donated compute. Every dollar goes directly to running the pipeline and publishing more hypotheses.

**[→ Donate on Open Collective](https://opencollective.com)**

Transparent finances. Every expense publicly visible.

---

## License

MIT License — use it, fork it, build on it. See [LICENSE](LICENSE).
