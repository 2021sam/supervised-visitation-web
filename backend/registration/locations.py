"""Read, validate and save preferred visitation locations."""

import re


LOCATION_FIELDS = (
    "location_name",
    "address",
    "city",
    "state_code",
    "zip_code",
    "location_type",
    "location_fee",
)


def validate_location(location):
    if not isinstance(location, dict):
        raise ValueError("Invalid location.")

    if set(location) - set(LOCATION_FIELDS):
        raise ValueError("Unsupported location fields.")

    result = {}

    for field in LOCATION_FIELDS[:-1]:
        value = location.get(field)

        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{field} is required.")

        result[field] = value.strip()

    result["state_code"] = result["state_code"].upper()
    result["location_type"] = result["location_type"].lower()

    if not re.fullmatch(r"[A-Z]{2}", result["state_code"]):
        raise ValueError("Invalid state code.")

    if not re.fullmatch(r"[0-9]{5}", result["zip_code"]):
        raise ValueError("Invalid ZIP code.")

    if result["location_type"] not in ("indoor", "outdoor", "both"):
        raise ValueError("Invalid location type.")

    fee = location.get("location_fee")

    if fee is not None and (
        type(fee) is not int
        or fee < 0
        or fee > 9223372036854775807
    ):
        raise ValueError("Invalid location fee.")

    result["location_fee"] = fee

    return result


def read_locations(db, registration_id):
    rows = db.execute("""
        SELECT location_name, address, city,
               state_code, zip_code, location_type,
               location_fee
        FROM registration_locations
        WHERE registration_id = ?
        ORDER BY location_id
    """, (registration_id,))

    return [dict(row) for row in rows]


def save_locations(db, registration_id, locations):
    if not isinstance(locations, list):
        raise ValueError("Locations must be a list.")

    validated = [
        validate_location(location)
        for location in locations
    ]

    db.execute("""
        DELETE FROM registration_locations
        WHERE registration_id = ?
    """, (registration_id,))

    db.executemany("""
        INSERT INTO registration_locations (
            registration_id,
            location_name,
            address,
            city,
            state_code,
            zip_code,
            location_type,
            location_fee
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, [
        (
            registration_id,
            *(location[field] for field in LOCATION_FIELDS),
        )
        for location in validated
    ])
