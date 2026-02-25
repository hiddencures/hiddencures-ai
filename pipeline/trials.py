"""Async ClinicalTrials.gov v2 API client.

Searches for clinical trials involving a given drug–disease pair and returns
structured results.  Terminated and withdrawn trials are preserved with their
``whyStopped`` reason — these are high-value repurposing signals.
"""

import logging
from typing import Optional

import httpx
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from pipeline.name_utils import disease_query_variants

logger = logging.getLogger(__name__)

_BASE_URL = "https://clinicaltrials.gov/api/v2/studies"


@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=2, max=30),
    retry=retry_if_exception_type((httpx.HTTPStatusError, httpx.ConnectError)),
    reraise=True,
)
async def _fetch_trials(drug: str, condition: str) -> list[dict]:
    """Execute a single search against ClinicalTrials.gov."""
    params = {
        "query.intr": drug,
        "query.cond": condition,
        "fields": (
            "NCTId,BriefTitle,OverallStatus,StartDate,"
            "CompletionDate,WhyStopped,Phase"
        ),
        "format": "json",
        "pageSize": 20,
    }

    async with httpx.AsyncClient() as client:
        response = await client.get(_BASE_URL, params=params, timeout=15.0)
        response.raise_for_status()
        data = response.json()

    trials: list[dict] = []
    for study in data.get("studies", []):
        proto = study.get("protocolSection", {})
        id_mod: dict = proto.get("identificationModule", {})
        status_mod: dict = proto.get("statusModule", {})
        design_mod: dict = proto.get("designModule", {})

        nct_id: Optional[str] = id_mod.get("nctId")
        status: Optional[str] = status_mod.get("overallStatus")
        why_stopped: Optional[str] = status_mod.get("whyStopped")
        phases: list = design_mod.get("phases", [])

        trials.append(
            {
                "nct_id": nct_id,
                "title": id_mod.get("briefTitle"),
                "status": status,
                "why_stopped": why_stopped,
                "phase": phases,
                "url": f"https://clinicaltrials.gov/study/{nct_id}" if nct_id else None,
            }
        )
    return trials


async def search_trials(drug: str, disease: str) -> list[dict]:
    """Search ClinicalTrials.gov for trials involving *drug* and *disease*.

    Tries progressively broader disease name variants until results are
    found.  Returns a list of dicts with keys: ``nct_id``, ``title``,
    ``status``, ``why_stopped``, ``phase``, ``url``.
    """
    for variant in disease_query_variants(disease):
        trials = await _fetch_trials(drug, variant)
        if trials:
            logger.info(
                "ClinicalTrials: %d trials for %s + %s",
                len(trials), drug, variant,
            )
            return trials

    logger.info("ClinicalTrials: 0 trials for %s + %s", drug, disease)
    return []
