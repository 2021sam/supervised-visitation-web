"""Read supervisor listings from the directory database."""

import sqlite3
from contextlib import closing
from pathlib import Path

from backend.publication.schema import PUBLIC_COLUMNS
from backend.publication.public_fields import public_profile
from backend.publication.registrations import read_registrations
from backend.registration.database import DATABASE_PATH as REGISTRATION_DATABASE
from backend.database.locations import read_published_locations

DATABASE = Path(__file__).resolve().parents[2] / "data" / "directory.db"


def list_supervisors(state_code=None, county=None):
    public_fields = ", ".join(
        f"s.{field}" for field in PUBLIC_COLUMNS
    )

    query = f"""
        SELECT DISTINCT
            s.supervisor_id,
            s.name,
            s.phone,
            s.email,
            s.website,
            s.address,
            s.city,
            s.state_code,
            s.zip_code,
            s.latitude,
            s.longitude,
            s.service_area,
            s.service_zip_code,
            s.languages,
            s.service_counties,
            s.additional_info,
            {public_fields}
        FROM supervisors s
        JOIN supervisor_courts c
            ON c.supervisor_id = s.supervisor_id
        WHERE s.supervisor_id < 0
    """

    parameters = []

    if state_code:
        query += " AND c.state_code = ?"
        parameters.append(state_code.strip().upper())

    if county:
        query += " AND c.county = ? COLLATE NOCASE"
        parameters.append(county.strip())

    query += " ORDER BY s.name COLLATE NOCASE, s.supervisor_id"

    with closing(sqlite3.connect(
        DATABASE.as_uri() + "?mode=ro", uri=True
    )) as connection:
        connection.row_factory = sqlite3.Row
        supervisors = [
            dict(row)
            for row in connection.execute(query, parameters)
        ]

        eligible_registrations = {
            -registration["registration_id"]: registration
            for registration in read_registrations(REGISTRATION_DATABASE)
        }

        supervisors = [
            supervisor for supervisor in supervisors
            if supervisor["supervisor_id"] in eligible_registrations
        ]

        locations = read_published_locations(connection)

        for supervisor in supervisors:
            registration = eligible_registrations[
                supervisor["supervisor_id"]
            ]

            current_public = public_profile(registration)

            supervisor["credentialed"] = registration["credentialed"]

            for field in ("phone", "email", "phone_is_cell"):
                supervisor[field] = current_public[field]

            supervisor["preferred_locations"] = locations.get(
                supervisor["supervisor_id"], []
            )

        return supervisors
