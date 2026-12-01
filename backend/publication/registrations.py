"""Read eligible provider registrations for directory publication."""

import sqlite3

from contextlib import closing
from pathlib import Path

from backend.registration.database import DATABASE_PATH
from backend.registration.status import validate_publication
from backend.registration.travel_rates import read_travel_rates
from backend.registration.locations import read_locations
from backend.publication.eligibility import (
    PublicationEligibilityError,
    is_credentialed,
    validate_publication_eligibility,
)


def read_registrations(database_path=DATABASE_PATH):
    """Return only active, eligible provider registrations."""

    uri = Path(database_path).resolve().as_uri() + "?mode=ro"

    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.row_factory = sqlite3.Row
        db.execute("BEGIN")

        registrations = []

        for row in db.execute("""
            SELECT *
            FROM registrations
            WHERE status = 'active'
            ORDER BY registration_id
        """):
            registration = dict(row)

            try:
                validate_publication(registration)
            except ValueError:
                continue

            try:
                validate_publication_eligibility(
                    db, registration
                )
            except PublicationEligibilityError:
                continue

            registration.update(
                read_travel_rates(
                    db,
                    registration["registration_id"],
                )
            )

            registration["preferred_locations"] = read_locations(
                db,
                registration["registration_id"],
            )

            registration["credentialed"] = is_credentialed(
                db, registration
            )

            registrations.append(registration)

        return registrations
