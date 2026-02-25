"""Initialize the hypothesis database.

Creates the SQLite database file and all tables defined in
``storage/models.py``.

Usage::

    python scripts/init_db.py
"""

import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from storage.db import DATABASE_URL, init_db


def main() -> None:
    """Create the database and tables."""
    db_path = DATABASE_URL.replace("sqlite:///", "")
    os.makedirs(os.path.dirname(db_path) or ".", exist_ok=True)

    init_db()

    print(f"  Created database at {db_path}")
    print("  Tables initialized: hypotheses, evidence")
    print("  Ready.")


if __name__ == "__main__":
    main()
