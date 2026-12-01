"""Additive migrations for professional verification storage."""


REVISION_TABLES = (
    "provider_verifications",
    "verification_identity_checks",
    "verification_court_evidence",
    "verification_qualification_checks",
)


def migrate_submission_revisions(db):
    """Add submission revision columns without removing existing data."""

    for table in REVISION_TABLES:
        columns = {
            row[1]
            for row in db.execute(
                f"PRAGMA table_info({table})"
            )
        }

        if not columns:
            raise RuntimeError(
                f"Verification table not initialized: {table}"
            )

        if "submission_revision" not in columns:
            db.execute(f"""
                ALTER TABLE {table}
                ADD COLUMN submission_revision
                    INTEGER NOT NULL DEFAULT 0
                    CHECK (submission_revision >= 0)
            """)
