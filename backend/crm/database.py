import sqlite3
from contextlib import closing
from pathlib import Path

DATABASE_PATH = Path("data/crm.db")


def connect():
    return sqlite3.connect(DATABASE_PATH)


def initialize():
    DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)

    with closing(connect()) as db, db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS family_crm (
                email TEXT PRIMARY KEY,
                records TEXT NOT NULL CHECK(json_valid(records)),
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)

    DATABASE_PATH.chmod(0o600)
