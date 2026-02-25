"""Drug and disease name utilities for external API queries.

Hetionet uses canonical names (e.g. "malignant glioma") that may not
match what PubMed or ClinicalTrials.gov expect.  This module generates
query variations to improve recall.
"""

_DISEASE_MODIFIERS = frozenset(
    {
        "malignant",
        "benign",
        "primary",
        "secondary",
        "chronic",
        "acute",
        "familial",
        "hereditary",
        "idiopathic",
        "recurrent",
        "progressive",
        "metastatic",
        "advanced",
        "infantile",
        "juvenile",
        "adult",
        "congenital",
        "autoimmune",
    }
)


def disease_query_variants(disease_name: str) -> list[str]:
    """Return a list of progressively broader disease name variants.

    >>> disease_query_variants("malignant glioma")
    ['malignant glioma', 'glioma']
    >>> disease_query_variants("breast cancer")
    ['breast cancer']
    """
    variants: list[str] = [disease_name]
    words = disease_name.lower().split()

    if len(words) >= 2:
        core = [w for w in words if w not in _DISEASE_MODIFIERS]
        short = " ".join(core)
        if short and short != disease_name.lower():
            variants.append(short)

    return variants
