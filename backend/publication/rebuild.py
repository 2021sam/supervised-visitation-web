"""Build and validate an authorized-only public directory database."""

import os
import sqlite3

from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from backend.importers.supervisors import SOURCE, DESTINATION
from backend.registration.database import DATABASE_PATH
from backend.publication.clear_providers import clear_public_providers
from backend.publication.schema import extend_schema
from backend.publication.registrations import read_registrations
from backend.publication.merge_plan import build_merge_plan
from backend.publication.merge import apply_merge_plan
from backend.publication.locking import publication_lock


SCHEMA = Path(__file__).resolve().parents[1] / "database" / "schema.sql"


def _rebuild_directory(
    source_path=SOURCE,
    destination_path=DESTINATION,
    registration_path=DATABASE_PATH,
):
    """Regenerate public listings exclusively from eligible registrations.

    source_path is retained for compatibility with existing callers.
    The private acquisition database is never opened.
    """

    destination = Path(destination_path).resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)

    registrations = read_registrations(registration_path)

    with TemporaryDirectory(dir=destination.parent) as directory:
        candidate = Path(directory) / "directory.db"

        with closing(sqlite3.connect(candidate)) as db:
            if destination.exists():
                with closing(sqlite3.connect(
                    destination.as_uri() + "?mode=ro",
                    uri=True,
                )) as existing:
                    existing.backup(db)

            db.row_factory = sqlite3.Row
            db.executescript(SCHEMA.read_text())
            db.execute("PRAGMA foreign_keys = ON")
            db.execute("PRAGMA secure_delete = ON")

            with db:
                db.execute("BEGIN IMMEDIATE")

                extend_schema(db)

                removed = clear_public_providers(db)

                plan = build_merge_plan([], registrations)

                counts = apply_merge_plan(db, plan)

            db.execute("VACUUM")

            integrity = db.execute(
                "PRAGMA integrity_check"
            ).fetchone()[0]

            violations = db.execute(
                "PRAGMA foreign_key_check"
            ).fetchall()

            if integrity != "ok" or violations:
                raise RuntimeError(
                    "Directory validation failed."
                )

            published = db.execute("""
                SELECT COUNT(*)
                FROM supervisors
            """).fetchone()[0]

            if published != len(registrations):
                raise RuntimeError(
                    "Published provider count does not match "
                    "eligible registration count."
                )

            if db.execute("""
                SELECT COUNT(*)
                FROM supervisors
                WHERE supervisor_id >= 0
            """).fetchone()[0]:
                raise RuntimeError(
                    "Unexpected non-registration provider ID."
                )

            if db.execute("""
                SELECT COUNT(*)
                FROM supervisor_sources
            """).fetchone()[0]:
                raise RuntimeError(
                    "Unexpected acquisition source associations."
                )

        os.replace(candidate, destination)

    print("Previous public provider records removed:", removed)
    print("Registration publication:", counts)
    print("Authorized public providers:", published)

    return published


def rebuild_directory(
    source_path=SOURCE,
    destination_path=DESTINATION,
    registration_path=DATABASE_PATH,
):
    with publication_lock(destination_path):
        return _rebuild_directory(
            source_path=source_path,
            destination_path=destination_path,
            registration_path=registration_path,
        )
