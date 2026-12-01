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


def migrate_approval_history(db):
    """Allow repeated approvals while preserving historical snapshots."""

    table = db.execute("""
        SELECT sql FROM sqlite_master
        WHERE type = 'table'
          AND name = 'verification_approvals'
    """).fetchone()

    if table is None:
        raise RuntimeError("Approval table not initialized.")

    old_constraint = "UNIQUE (verification_id, submission_revision),"

    old_identity = "identity_check_id INTEGER NOT NULL,"

    if old_constraint not in table[0] and old_identity not in table[0]:
        return

    columns = ", ".join(
        row[1]
        for row in db.execute(
            "PRAGMA table_info(verification_approvals)"
        )
    )

    new_schema = table[0].replace(
        old_constraint, ""
    ).replace(
        old_identity, "identity_check_id INTEGER,"
    ).replace(
        "verification_approvals",
        "verification_approvals_new",
        1,
    )

    db.execute(new_schema)

    db.execute(f"""
        INSERT INTO verification_approvals_new ({columns})
        SELECT {columns}
        FROM verification_approvals
    """)

    db.execute("DROP TABLE verification_approvals")

    db.execute("""
        ALTER TABLE verification_approvals_new
        RENAME TO verification_approvals
    """)

    if db.execute("PRAGMA foreign_key_check").fetchone():
        raise RuntimeError("Approval migration integrity check failed.")



def migrate_court_validation_result(db):
    """Persist automatic court directory validation results."""

    columns = {
        row[1]
        for row in db.execute(
            "PRAGMA table_info(provider_verifications)"
        )
    }

    if not columns:
        raise RuntimeError(
            "Verification table not initialized."
        )

    if "court_validation_result" not in columns:
        db.execute("""
            ALTER TABLE provider_verifications
            ADD COLUMN court_validation_result TEXT
        """)
