"""Async OpenFDA client for drug labels and adverse-event reports.

* ``get_drug_label`` — retrieves mechanism of action and pharmacodynamics
  text from the structured product label.
* ``query_faers`` — fetches the top adverse-event terms for a drug from
  the FDA Adverse Event Reporting System (FAERS).
"""

import logging
import os
from typing import Optional

import httpx
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

logger = logging.getLogger(__name__)

FDA_API_KEY: Optional[str] = os.getenv("FDA_API_KEY") or None
_LABEL_URL = "https://api.fda.gov/drug/label.json"
_EVENT_URL = "https://api.fda.gov/drug/event.json"


def _api_params(extra: dict) -> dict:
    """Inject the optional API key into request params."""
    if FDA_API_KEY:
        extra["api_key"] = FDA_API_KEY
    return extra


@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=2, max=30),
    retry=retry_if_exception_type((httpx.HTTPStatusError, httpx.ConnectError)),
    reraise=True,
)
async def get_drug_label(drug_name: str) -> Optional[dict]:
    """Fetch mechanism-of-action and pharmacodynamics from the FDA label.

    Returns a dict with keys ``mechanism_of_action``,
    ``pharmacodynamics``, and ``indications``, or *None* if no label
    is found.
    """
    search = f'openfda.brand_name:"{drug_name}"+openfda.generic_name:"{drug_name}"'
    params = _api_params({"search": search, "limit": 1})

    async with httpx.AsyncClient() as client:
        resp = await client.get(_LABEL_URL, params=params, timeout=15.0)
        if resp.status_code == 404:
            logger.debug("FDA label: not found for %s", drug_name)
            return None
        resp.raise_for_status()
        data = resp.json()

    results = data.get("results", [])
    if not results:
        return None

    label = results[0]
    openfda = label.get("openfda", {})

    def _first(field: str) -> Optional[str]:
        val = label.get(field)
        if isinstance(val, list) and val:
            return val[0]
        return val

    def _join_list(field: str) -> Optional[str]:
        val = openfda.get(field)
        if isinstance(val, list) and val:
            return "; ".join(val)
        return None

    moa = _first("mechanism_of_action")
    moa_source = "structured" if moa else None

    if not moa:
        moa = _first("clinical_pharmacology")
        if moa:
            moa_source = "clinical_pharmacology"

    if not moa:
        moa = _first("description")
        if moa:
            moa_source = "description"

    pharm_classes = {
        "pharm_class_moa": _join_list("pharm_class_moa"),
        "pharm_class_epc": _join_list("pharm_class_epc"),
        "pharm_class_pe": _join_list("pharm_class_pe"),
    }
    pharm_classes = {k: v for k, v in pharm_classes.items() if v}

    if not moa and pharm_classes:
        moa = "; ".join(pharm_classes.values())
        moa_source = "openfda_pharm_class"

    result = {
        "mechanism_of_action": moa,
        "moa_source": moa_source,
        "pharmacodynamics": _first("pharmacodynamics"),
        "indications": _first("indications_and_usage"),
        "pharm_classes": pharm_classes if pharm_classes else None,
    }
    logger.info(
        "FDA label: retrieved for %s (MoA: %s via %s)",
        drug_name,
        "yes" if moa else "no",
        moa_source or "none",
    )
    return result


@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=2, max=30),
    retry=retry_if_exception_type((httpx.HTTPStatusError, httpx.ConnectError)),
    reraise=True,
)
async def query_faers(drug_name: str, limit: int = 10) -> list[dict]:
    """Fetch the top adverse-event reaction terms for *drug_name* from FAERS.

    Returns a list of ``{"term": str, "count": int}`` dicts sorted by
    descending count.
    """
    search = f'patient.drug.medicinalproduct:"{drug_name}"'
    params = _api_params(
        {"search": search, "count": "patient.reaction.reactionmeddrapt.exact", "limit": limit}
    )

    async with httpx.AsyncClient() as client:
        resp = await client.get(_EVENT_URL, params=params, timeout=15.0)
        if resp.status_code == 404:
            logger.debug("FAERS: no events for %s", drug_name)
            return []
        resp.raise_for_status()
        data = resp.json()

    results = [
        {"term": r.get("term", ""), "count": r.get("count", 0)}
        for r in data.get("results", [])
    ]
    logger.info("FAERS: %d event terms for %s", len(results), drug_name)
    return results
