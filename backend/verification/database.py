"""Initialize professional verification storage."""

from contextlib import closing
from pathlib import Path

from backend.registration.database import DATABASE_PATH, connect
from backend.verification.migrations import (
    migrate_submission_revisions,
)


SCHEMA_PATH = Path(__file__).with_name("schema.sql")


def initialize(database_path=DATABASE_PATH):
    with closing(connect(database_path)) as db, db:
        db.executescript(
            SCHEMA_PATH.read_text(encoding="utf-8")
        )

        db.execute("BEGIN IMMEDIATE")
        migrate_submission_revisions(db)

    return database_path
