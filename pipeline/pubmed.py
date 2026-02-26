"""Async PubMed client using Biopython's Entrez API.

Searches for papers co-mentioning a drug and disease, retrieves abstracts,
and returns structured results.  Includes rate-limit handling via an async
semaphore and tenacity retry with exponential back-off.
"""

import asyncio
import logging
import os
from typing import Optional

from Bio import Entrez
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from pipeline.name_utils import disease_query_variants

logger = logging.getLogger(__name__)

Entrez.email = os.getenv("NCBI_EMAIL", "research@hiddencures.org")
Entrez.api_key = os.getenv("NCBI_API_KEY") or None

# 10 req/s with key, 3 req/s without — use semaphore to enforce
_MAX_CONCURRENT = 10 if Entrez.api_key else 3
_SEMAPHORE: Optional[asyncio.Semaphore] = None


def _get_semaphore() -> asyncio.Semaphore:
    """Lazily create the semaphore inside the running event loop."""
    global _SEMAPHORE  # noqa: PLW0603
    if _SEMAPHORE is None:
        _SEMAPHORE = asyncio.Semaphore(_MAX_CONCURRENT)
    return _SEMAPHORE


def _extract_year(article: dict) -> Optional[str]:
    """Pull the publication year from an article record."""
    try:
        date = article["Journal"]["JournalIssue"]["PubDate"]
        return date.get("Year")
    except (KeyError, TypeError):
        return None


@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=2, max=30),
    retry=retry_if_exception_type((IOError, RuntimeError)),
    reraise=True,
)
def _esearch(query: str, max_results: int) -> list[str]:
    """Synchronous Entrez.esearch wrapper with retry."""
    handle = Entrez.esearch(db="pubmed", term=query, retmax=max_results)
    results = Entrez.read(handle)
    handle.close()
    return results.get("IdList", [])


@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=2, max=30),
    retry=retry_if_exception_type((IOError, RuntimeError)),
    reraise=True,
)
def _efetch(pmids: list[str]) -> list[dict]:
    """Synchronous Entrez.efetch wrapper with retry."""
    handle = Entrez.efetch(
        db="pubmed", id=",".join(pmids), rettype="abstract", retmode="xml"
    )
    records = Entrez.read(handle)
    handle.close()
    return records.get("PubmedArticle", [])


async def search_pubmed(
    drug: str, disease: str, max_results: int = 10
) -> list[dict]:
    """Search PubMed for papers co-mentioning *drug* and *disease*.

    Tries a targeted title/abstract query first, then falls back to a
    broader all-fields query if no results are found.

    Returns a list of dicts with keys: ``pmid``, ``title``, ``abstract``,
    ``year``, ``url``.
    """
    variants = disease_query_variants(disease)
    queries: list[str] = []
    for d in variants:
        queries.append(f'"{drug}"[Title/Abstract] AND "{d}"[Title/Abstract]')
    for d in variants:
        queries.append(f'"{drug}" AND "{d}"')

    sem = _get_semaphore()
    pmids: list[str] = []

    for query in queries:
        async with sem:
            loop = asyncio.get_running_loop()
            pmids = await loop.run_in_executor(None, _esearch, query, max_results)
        if pmids:
            break

    if not pmids:
        logger.debug("PubMed: 0 results for %s + %s", drug, disease)
        return []

    async with sem:
        loop = asyncio.get_running_loop()
        articles = await loop.run_in_executor(None, _efetch, pmids)

    results: list[dict] = []
    for record in articles:
        try:
            article = record["MedlineCitation"]["Article"]
            pmid = str(record["MedlineCitation"]["PMID"])
            abstract_parts = article.get("Abstract", {}).get("AbstractText", [])
            abstract_text = " ".join(str(p) for p in abstract_parts)

            results.append(
                {
                    "pmid": pmid,
                    "title": str(article.get("ArticleTitle", "")),
                    "abstract": abstract_text,
                    "year": _extract_year(article),
                    "url": f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
                }
            )
        except (KeyError, TypeError) as exc:
            logger.warning("PubMed: skipping malformed record: %s", exc)

    logger.info("PubMed: %d results for %s + %s", len(results), drug, disease)
    return results
