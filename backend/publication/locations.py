"""Publish provider-selected visitation locations."""

from backend.registration.locations import LOCATION_FIELDS


def publish_locations(db, supervisor_id, locations):
    db.execute(
        "DELETE FROM supervisor_locations WHERE supervisor_id = ?",
        (supervisor_id,),
    )

    db.executemany("""
        INSERT INTO supervisor_locations (
            supervisor_id,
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
            supervisor_id,
            *(location[field] for field in LOCATION_FIELDS),
        )
        for location in locations
    ])
