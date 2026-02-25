# Ethics & Responsible AI — OpenCures AI

This document outlines the ethical principles, limitations, and responsible use guidelines for OpenCures AI. It is not an afterthought — it is a core part of the project's design.

---

## What This System Is

OpenCures AI is a computational hypothesis generation tool. It identifies statistical and biological connections between existing drugs and diseases in publicly available data, and uses AI reasoning to articulate those connections as structured research hypotheses.

**The output is a starting point for scientific investigation, not a conclusion.**

---

## What This System Is Not

**Not medical advice.** No output from this system should be used by any individual to make decisions about their own medical care. The distance between a computational hypothesis and a proven, safe clinical intervention is enormous and requires rigorous experimental validation.

**Not a diagnostic tool.** This system does not diagnose conditions, assess individual patient situations, or make recommendations for any specific person.

**Not a substitute for clinical judgment.** The hypotheses generated here are inputs for trained scientists and physicians. They are not outputs for patients or caregivers to act on directly.

---

## Transparency Commitments

**Full methodology disclosure.** The complete source code is open. The data sources are documented. The prompts used for LLM reasoning are in the codebase. Anyone can audit how a hypothesis was generated.

**Explicit uncertainty.** Every hypothesis is published with a confidence score and a confidence reasoning statement that explicitly describes what we know, what we don't know, and what the contradicting evidence is. We never present a hypothesis as more certain than the evidence supports.

**Reasoning chains preserved.** The raw LLM reasoning chain — including the chain-of-thought before the structured output — is stored alongside every hypothesis. Researchers can see exactly how the AI reasoned, not just what it concluded.

**No hidden failures.** When the pipeline produces low-quality outputs, we say so. Hypotheses below our minimum quality threshold are not published. The scoring methodology is documented.

---

## Limitations to Communicate Clearly

**Knowledge graph limitations.** Hetionet and similar graphs encode relationships from published literature, which has known biases. Diseases that are less studied (often because they primarily affect marginalized populations) have fewer edges in the graph and may produce weaker signals. This is a structural bias we cannot fully correct but should name explicitly.

**LLM reasoning limitations.** Large language models can produce confident-sounding reasoning that is subtly wrong. Our structured output format and explicit uncertainty requirements reduce but do not eliminate this risk. Every hypothesis requires expert evaluation before it is treated as scientifically credible.

**Publication bias in literature.** PubMed reflects published research, which has well-documented biases toward positive results, toward diseases with commercial interest, and toward research from well-funded institutions. Our evidence gathering inherits these biases.

**Temporal lag.** The pipeline reflects the state of databases and literature at the time of a run. Hypotheses are not continuously updated unless the pipeline is explicitly re-run on a disease.

**Missing mechanism ≠ no mechanism.** When our reasoning agent can't articulate a clear mechanism, it could mean no mechanism exists, or it could mean the mechanism is real but not yet characterized in the literature the pipeline accesses. These are different situations, and we try to distinguish them — but we can't always.

---

## Data Ethics

**No patient data.** All data sources used are public databases. No individual patient records are processed. No personal health information is collected from users of this platform.

**Consent and access.** For any population-level databases used (UK Biobank, All of Us, MIMIC), we comply fully with the access agreements and ethical requirements of those data providers. Data use is strictly limited to the research purposes described in our access applications.

**Public outputs.** All hypothesis outputs are public by design. This is intentional and consistent with our mission. However, we will not publish outputs that could be used to cause harm — for example, we will not publish hypotheses suggesting repurposing of controlled substances in ways that could facilitate substance abuse.

---

## Conflicts of Interest Policy

This project will not accept funding from:
- Pharmaceutical companies with a financial interest in the hypothesis outputs
- Organizations whose mission conflicts with open access to medical research
- Any source that requires non-disclosure of findings or creates pressure to suppress results

All funding sources and amounts are publicly disclosed through Open Collective. All expenses are publicly visible.

Project maintainers with any potential conflict of interest on a specific hypothesis (e.g., financial interest in a drug being investigated) must disclose that conflict and recuse themselves from decisions about that hypothesis.

---

## Responsible Disclosure for High-Confidence Findings

When the pipeline produces a high-confidence hypothesis — particularly one that suggests a currently available, inexpensive drug might be effective for a serious condition — we have a responsibility to handle it carefully:

1. The hypothesis is flagged for human expert review before publication
2. We reach out proactively to relevant researchers or patient organizations to alert them to the finding
3. We publish with clear framing: "This computational hypothesis warrants investigation" — not "This drug treats this disease"
4. We actively support researchers who want to investigate the hypothesis

We never use high-confidence findings for press releases or fundraising before they have received scientific review.

---

## AI Transparency

This project uses large language models (specifically Anthropic's Claude) in the reasoning layer. We are transparent about this:

- Every hypothesis record includes the model version used to generate it
- We do not claim that LLM outputs represent independent scientific reasoning — they represent pattern synthesis over training data, applied to the evidence we provide
- We follow developments in AI reliability and update our practices when better approaches become available
- We welcome scrutiny of our prompting methodology and publish it openly

---

## Community Standards

This is an open-source project that welcomes contributions. All contributors are expected to uphold these standards:

- Do not contribute code or data intended to manipulate outputs in favor of specific drugs or companies
- Do not use access to the pipeline or database to generate content for medical marketing or patient-facing health claims
- Report concerns about hypothesis quality or ethical issues through GitHub Issues or directly to project maintainers
- Treat all community members with respect in discussions and code review

---

## When Things Go Wrong

If a published hypothesis is found to be based on erroneous reasoning, flawed data, or has been misused in a way that causes harm:

1. The hypothesis is immediately marked as retracted with a clear explanation
2. The error is documented publicly — we don't quietly delete mistakes
3. We notify any researchers we know to be investigating the hypothesis
4. We analyze how the error occurred and update the pipeline to prevent recurrence
5. If harm has resulted, we cooperate fully with any relevant review process

---

## A Note on Desperation

People with serious, untreatable diseases — or the families of people with such diseases — may read hypotheses from this platform and feel hope. That is both the point of this work and our greatest responsibility.

We will not inflate confidence scores to generate excitement. We will not publish underdeveloped hypotheses to appear more productive. We will not write hypothesis descriptions in ways designed to give false hope.

The most compassionate thing we can do for someone with an untreatable disease is give researchers accurate, honest signals to follow — not tell patients what they want to hear. We take that responsibility seriously.
