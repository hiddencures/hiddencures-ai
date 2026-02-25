# Contributing to OpenCures AI

Thank you for your interest in contributing. This project exists because of people who believe that open science, patient advocacy, and AI can combine to do something genuinely good. Every contribution matters.

---

## Ways to Contribute

### Code Contributions
Build or improve the pipeline, UI, data integrations, or infrastructure.

### Scientific Review
If you have domain expertise in biology, pharmacology, oncology, neurology, or any disease area, reviewing published hypotheses for plausibility is enormously valuable. You don't need to write code.

### Data & Integrations
Help us connect to new data sources, improve identifier mapping, or integrate population-level datasets.

### Compute Funding
[Donate on Open Collective](https://opencollective.com) — every dollar goes directly to running the pipeline and publishing more hypotheses.

### Spread the Word
Share the project with researchers, patient advocates, rare disease foundations, science journalists, and anyone who might find a hypothesis useful.

---

## Code Contributions

### Getting Started

1. Read [SETUP.md](docs/SETUP.md) to get the project running locally
2. Browse [GitHub Issues](https://github.com/your-org/opencures-ai/issues) for open tasks
3. Comment on an issue to express interest before starting work (avoids duplicated effort)
4. Fork the repo and create a branch for your work
5. Submit a Pull Request when ready

### Good First Issues

Look for issues tagged `good-first-issue`. These are scoped, well-defined tasks that don't require deep knowledge of the full system:
- Adding a new API data source
- Improving error handling in an existing client
- Adding test coverage for existing functions
- Improving the Streamlit UI
- Documentation improvements

### Code Standards

**Python style:** Black for formatting, Ruff for linting. Run before committing:
```bash
black .
ruff check .
```

**Type hints:** Required for all new public functions.

**Docstrings:** Required for all public functions and classes. Describe what the function does, its parameters, and what it returns.

**Tests:** New features should include tests. Bug fixes should include a test that would have caught the bug.

**Async:** All external API calls must be `async`. Use `asyncio.gather()` for parallel calls.

**Error handling:** Never let a failure in one data source crash the entire pipeline. Use `return_exceptions=True` in gather calls and log errors to state.

### Pull Request Process

1. Describe what your PR does and why
2. Reference the issue it addresses (`Fixes #123`)
3. Ensure all tests pass (`pytest -v`)
4. Ensure code is formatted and linted
5. For pipeline changes, include a sample output showing the PR works end-to-end
6. Be patient — reviews may take a few days

---

## Scientific Review Contributions

If you're a researcher, clinician, or scientist, you can contribute without writing code:

**Review published hypotheses.** Visit the hypothesis browser and look at hypotheses in your area of expertise. For each:
- Is the proposed mechanism biologically plausible?
- Is the evidence summary accurate?
- Is the confidence score appropriate?
- Is there important contradicting evidence we've missed?

You can submit feedback through GitHub Discussions or by opening an Issue tagged `hypothesis-review`.

**Suggest disease focus areas.** Which diseases most need attention? Where is the unmet need highest and existing research most sparse?

**Validate against your clinical experience.** If you've observed unexpected drug responses in patients, those observations — properly anonymized and in aggregate — can be the most powerful signals we have.

---

## Domain Expertise Areas We Need

The following areas are currently underrepresented in our reviewer community:

- Rare pediatric diseases
- Tropical and neglected diseases
- Neurodegenerative diseases
- Rare metabolic disorders
- Rare immunological conditions

If you have expertise in any of these areas and are willing to occasionally review a hypothesis or two, please introduce yourself in GitHub Discussions.

---

## Reporting Issues

**Bug reports:** Open a GitHub Issue with:
- What you expected to happen
- What actually happened
- Steps to reproduce
- Your Python version and OS

**Hypothesis quality issues:** If a published hypothesis appears scientifically wrong, misleading, or potentially harmful, open an Issue tagged `hypothesis-quality` and describe the problem. We take these seriously.

**Security issues:** Do not open public issues for security vulnerabilities. Email the maintainers directly. We will respond within 48 hours.

---

## Code of Conduct

This project operates under a simple code of conduct:

**Be constructive.** Critique ideas and code, not people. Disagreements about scientific plausibility or engineering approaches are welcome and valuable. Personal attacks are not.

**Be honest.** Don't misrepresent your credentials, conflicts of interest, or the quality of your contributions.

**Be patient.** This is a small volunteer-driven project. Maintainers and reviewers have day jobs. Turnaround on issues and PRs may be slower than commercial open-source projects.

**Disclose conflicts.** If you work for a pharmaceutical company or have a financial interest in a drug being discussed, say so. We don't automatically exclude such contributions, but we require transparency.

Violations of these standards will result in removal from the project at maintainer discretion.

---

## Governance

In the current early phase, the project is maintained by its founders. Decisions about direction, architecture, and publication standards are made by maintainers, with community input through GitHub Discussions.

As the project grows, we intend to formalize governance with a small scientific advisory board and a community steering process. We'll announce this publicly when the time is right.

---

## Attribution

All contributors are credited in the repository. If your contribution leads to a published hypothesis, the contribution is noted in that hypothesis's metadata. If the project produces a scientific publication, significant contributors will be acknowledged.

---

## Questions?

Start a thread in [GitHub Discussions](https://github.com/your-org/opencures-ai/discussions). We're happy to help you find a way to contribute that matches your skills and interests.
