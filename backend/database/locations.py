"""Read published preferred visitation locations."""

from collections import defaultdict


def read_published_locations(db):
    locations = defaultdict(list)

    rows = db.execute("""
        SELECT
            supervisor_id,
            location_name,
            address,
            city,
            state_code,
            zip_code,
            location_type,
            location_fee
        FROM supervisor_locations
        ORDER BY supervisor_id, location_id
    """)

    for row in rows:
        location = dict(row)
        supervisor_id = location.pop("supervisor_id")
        locations[supervisor_id].append(location)

    return locations
