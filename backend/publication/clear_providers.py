"""Clear provider data before authorized directory regeneration."""

PROVIDER_TABLES = (
    "supervisor_locations",
    "supervisor_courts",
    "supervisor_sources",
    "supervisors",
)


def clear_public_providers(db):
    """Remove all public provider records within an existing transaction."""

    if not db.in_transaction:
        raise ValueError(
            "Public provider cleanup requires an active transaction."
        )

    if db.execute("PRAGMA foreign_keys").fetchone()[0] != 1:
        raise ValueError(
            "Public provider cleanup requires foreign key enforcement."
        )

    counts = {}

    for table in PROVIDER_TABLES:
        cursor = db.execute(f"DELETE FROM {table}")
        counts[table] = cursor.rowcount

    return counts
