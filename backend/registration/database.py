import sqlite3
from pathlib import Path

from backend.verification.migrations import (
    migrate_submission_revisions,
)


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATABASE_PATH = PROJECT_ROOT / "data" / "registration.db"
SCHEMA_PATH = Path(__file__).with_name("schema.sql")
VERIFICATION_SCHEMA_PATH = (
    PROJECT_ROOT / "backend" / "verification" / "schema.sql"
)



def connect(database_path=DATABASE_PATH):
    connection = sqlite3.connect(database_path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def initialize(database_path=DATABASE_PATH):
    database_path = Path(database_path)
    database_path.parent.mkdir(parents=True, exist_ok=True)

    connection = connect(database_path)

    try:
        connection.executescript(
            SCHEMA_PATH.read_text(encoding="utf-8")
        )
        connection.executescript(
            VERIFICATION_SCHEMA_PATH.read_text(encoding="utf-8")
        )
        connection.execute("BEGIN IMMEDIATE")
        migrate_submission_revisions(connection)
        connection.commit()
    finally:
        connection.close()

    return database_path


if __name__ == "__main__":
    print(initialize())
