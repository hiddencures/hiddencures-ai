"""Database engine and session management.

Provides a single ``get_engine()`` / ``get_session()`` pair that reads
``DATABASE_URL`` from the environment (defaulting to the SQLite path in
``data/hypotheses.db``).
"""

import json
import os
import uuid
from datetime import datetime, timezone
from typing import Optional

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from .models import Base, Evidence, Hypothesis

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///data/hypotheses.db")

_engine: Optional[Engine] = None
_SessionLocal: Optional[sessionmaker] = None


def get_engine() -> Engine:
    """Return (and cache) the SQLAlchemy engine."""
    global _engine  # noqa: PLW0603
    if _engine is None:
        _engine = create_engine(DATABASE_URL, echo=False)
    return _engine


def get_session() -> Session:
    """Return a new database session."""
    global _SessionLocal  # noqa: PLW0603
    if _SessionLocal is None:
        _SessionLocal = sessionmaker(bind=get_engine())
    return _SessionLocal()


def init_db() -> None:
    """Create all tables defined in ``models.py``."""
    engine = get_engine()
    Base.metadata.create_all(engine)


def save_hypothesis(record: dict) -> str:
    """Persist a full hypothesis record to the database.

    The *record* dict is expected to contain all fields produced by the
    scoring pipeline node.  Complex fields (lists, nested dicts) are
    serialised as JSON text into ``hypothesis_json``.

    The ``reasoning_chain`` column is **always** stored regardless of the
    verbose display flag.  It is the methodological record of how each
    hypothesis was generated — essential for scientific transparency,
    reproducibility audits, and future prompt-engineering diagnostics.
    """
    session = get_session()
    try:
        hyp = Hypothesis(
            id=record["id"],
            drug_name=record.get("drug_name", ""),
            disease_name=record.get("disease_name", ""),
            confidence_score=record.get("confidence_score"),
            novelty_score=record.get("_scores", {}).get("novelty"),
            actionability_score=record.get("_scores", {}).get("actionability"),
            hypothesis_json=json.dumps(record, default=str),
            reasoning_chain=record.get("reasoning_chain"),
            status=record.get("status", "draft"),
            created_at=datetime.now(timezone.utc),
            published_at=(
                datetime.now(timezone.utc)
                if record.get("status") == "published"
                else None
            ),
        )

        for ev in record.get("supporting_evidence", []):
            hyp.evidence_items.append(
                Evidence(
                    id=str(uuid.uuid4()),
                    evidence_type="supporting",
                    source_id=ev.get("source"),
                    content=ev.get("description"),
                    url=ev.get("url"),
                )
            )

        for ev in record.get("contradicting_evidence", []):
            hyp.evidence_items.append(
                Evidence(
                    id=str(uuid.uuid4()),
                    evidence_type="contradicting",
                    source_id=ev.get("source"),
                    content=ev.get("description"),
                    url=ev.get("url"),
                )
            )

        session.add(hyp)
        session.commit()
        return record["id"]
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
