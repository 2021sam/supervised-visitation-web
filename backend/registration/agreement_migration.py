"""Preserve agreement history across account restoration."""


def migrate_acceptance_cycles(db, schema):
    columns = {
        row[1] for row in db.execute(
            "PRAGMA table_info(registrations)"
        )
    }

    if "acceptance_cycle" not in columns:
        db.execute("""
            ALTER TABLE registrations
            ADD COLUMN acceptance_cycle INTEGER NOT NULL DEFAULT 0
        """)

    columns = {
        row[1] for row in db.execute(
            "PRAGMA table_info(provider_agreement_acceptances)"
        )
    }

    if "acceptance_cycle" in columns:
        return

    db.execute("""
        ALTER TABLE provider_agreement_acceptances
        RENAME TO previous_agreement_acceptances
    """)

    statement = schema.split(
        "CREATE TABLE IF NOT EXISTS provider_agreement_acceptances (",
        1,
    )[1].split(";", 1)[0]

    db.execute(
        "CREATE TABLE provider_agreement_acceptances (" + statement
    )

    db.execute("""
        INSERT INTO provider_agreement_acceptances (
            registration_id,
            agreement_version,
            agreement_sha256,
            agreement_text,
            publication_consent,
            accepted_at,
            acceptance_cycle
        )
        SELECT registration_id,
               agreement_version,
               agreement_sha256,
               agreement_text,
               publication_consent,
               accepted_at,
               0
        FROM previous_agreement_acceptances
    """)

    db.execute("DROP TABLE previous_agreement_acceptances")
