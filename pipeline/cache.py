"""Path-discovery cache for signal detection results.

The Hetionet graph is static, so path discovery for the same disease with the
same parameters always produces identical results.  This module stores and
retrieves those results as JSON files under ``data/cache/paths/``.
"""

import hashlib
import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from pipeline import VERSION

logger = logging.getLogger(__name__)

_CACHE_ROOT = Path(os.getenv("CACHE_DIR", "data/cache")) / "paths"


def _ensure_dir() -> None:
    _CACHE_ROOT.mkdir(parents=True, exist_ok=True)


def _param_hash(disease_node_id: str, max_hops: int, max_paths: int) -> str:
    """Deterministic short hash of the cache key parameters."""
    key = f"{disease_node_id}|{max_hops}|{max_paths}|{VERSION}"
    return hashlib.sha256(key.encode()).hexdigest()[:12]


def get_cache_path(
    disease_node_id: str, max_hops: int, max_paths: int
) -> Path:
    """Build a deterministic file path for the given parameters."""
    h = _param_hash(disease_node_id, max_hops, max_paths)
    safe_id = disease_node_id.replace("::", "_").replace(" ", "_")
    return _CACHE_ROOT / f"{safe_id}_{h}.json"


def load_path_cache(
    disease_node_id: str, max_hops: int, max_paths: int
) -> Optional[list[dict]]:
    """Return cached candidates list if a valid cache file exists, else None."""
    path = get_cache_path(disease_node_id, max_hops, max_paths)
    if not path.exists():
        return None

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        logger.warning("Cache file corrupt, ignoring: %s (%s)", path, exc)
        return None

    if data.get("pipeline_version") != VERSION:
        logger.info("Cache version mismatch (%s != %s), ignoring",
                     data.get("pipeline_version"), VERSION)
        return None

    return data.get("candidates")


def save_path_cache(
    disease_node_id: str,
    max_hops: int,
    max_paths: int,
    candidates: list[dict],
    disease_name: str,
) -> Path:
    """Save candidates to cache as JSON. Returns the path written."""
    _ensure_dir()
    path = get_cache_path(disease_node_id, max_hops, max_paths)

    envelope = {
        "disease_node_id": disease_node_id,
        "disease_name": disease_name,
        "max_hops": max_hops,
        "max_paths_per_drug": max_paths,
        "pipeline_version": VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "candidate_count": len(candidates),
        "candidates": candidates,
    }

    path.write_text(json.dumps(envelope, indent=2), encoding="utf-8")
    logger.info("Cache saved: %s (%d candidates)", path, len(candidates))
    return path


def invalidate_cache(disease_node_id: str) -> int:
    """Delete all cache files for *disease_node_id*. Returns count deleted."""
    if not _CACHE_ROOT.exists():
        return 0

    safe_id = disease_node_id.replace("::", "_").replace(" ", "_")
    count = 0
    for f in _CACHE_ROOT.glob(f"{safe_id}_*.json"):
        f.unlink()
        count += 1
        logger.info("Cache invalidated: %s", f)
    return count


def list_cached_diseases() -> list[dict]:
    """Return a summary of all cached disease entries.

    Each item has ``disease_name``, ``disease_node_id``, ``generated_at``,
    ``candidate_count``, ``max_hops``, ``max_paths_per_drug``, and ``file``.
    """
    if not _CACHE_ROOT.exists():
        return []

    summaries: list[dict] = []
    for f in sorted(_CACHE_ROOT.glob("*.json")):
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
            summaries.append(
                {
                    "disease_name": data.get("disease_name", "?"),
                    "disease_node_id": data.get("disease_node_id", "?"),
                    "generated_at": data.get("generated_at", "?"),
                    "candidate_count": data.get("candidate_count", 0),
                    "max_hops": data.get("max_hops"),
                    "max_paths_per_drug": data.get("max_paths_per_drug"),
                    "pipeline_version": data.get("pipeline_version"),
                    "file": str(f),
                }
            )
        except (json.JSONDecodeError, OSError):
            continue

    return summaries
