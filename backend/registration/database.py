import sqlite3

from backend.settings.business import (
    initialize as initialize_business_settings,
)

from backend.registration.agreement_migration import (
    migrate_acceptance_cycles,
)
from pathlib import Path

from backend.verification.migrations import (
    migrate_submission_revisions,
    migrate_approval_history,
    migrate_court_validation_result,
)


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATABASE_PATH = PROJECT_ROOT / "data" / "registration.db"
SCHEMA_PATH = Path(__file__).with_name("schema.sql")
VERIFICATION_SCHEMA_PATH = (
    PROJECT_ROOT / "backend" / "verification" / "schema.sql"
)



def connect(database_path=DATABASE_PATH):
    connection = sqlite3.connect(database_path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def initialize(database_path=DATABASE_PATH):
    database_path = Path(database_path)
    database_path.parent.mkdir(parents=True, exist_ok=True)

    connection = connect(database_path)

    try:
        connection.executescript(
            SCHEMA_PATH.read_text(encoding="utf-8")
        )
        connection.executescript(
            VERIFICATION_SCHEMA_PATH.read_text(encoding="utf-8")
        )
        connection.execute("BEGIN IMMEDIATE")
        initialize_business_settings(connection)
        columns = {
            row[1] for row in connection.execute(
                "PRAGMA table_info(provider_agreement_acceptances)"
            )
        }

        if "agreement_text" not in columns:
            connection.execute(
                "ALTER TABLE provider_agreement_acceptances "
                "ADD COLUMN agreement_text TEXT"
            )

        if "publication_consent" not in columns:
            connection.execute(
                "ALTER TABLE provider_agreement_acceptances "
                "ADD COLUMN publication_consent INTEGER NOT NULL "
                "DEFAULT 0 CHECK (publication_consent IN (0, 1))"
            )

        columns = {
            row[1] for row in connection.execute(
                "PRAGMA table_info(provider_agreement_acceptances)"
            )
        }

        if "agreement_text" not in columns:
            connection.execute(
                "ALTER TABLE provider_agreement_acceptances "
                "ADD COLUMN agreement_text TEXT"
            )

        if "publication_consent" not in columns:
            connection.execute(
                "ALTER TABLE provider_agreement_acceptances "
                "ADD COLUMN publication_consent INTEGER NOT NULL "
                "DEFAULT 0 CHECK (publication_consent IN (0, 1))"
            )

        migrate_submission_revisions(connection)
        migrate_approval_history(connection)
        migrate_court_validation_result(connection)

        registration_columns = {
            row[1] for row in connection.execute(
                "PRAGMA table_info(registrations)"
            )
        }
        if "account_status" not in registration_columns:
            connection.execute(
                "ALTER TABLE registrations "
                "ADD COLUMN account_status TEXT NOT NULL "
                "DEFAULT 'active' "
                "CHECK (account_status IN ('active', 'deleted'))"
            )

        connection.execute(
            "UPDATE registrations SET account_status = 'deleted' "
            "WHERE status = 'deleted' AND account_status != 'deleted'"
        )

        if "contact_publication" not in registration_columns:
            connection.execute(
                "ALTER TABLE registrations "
                "ADD COLUMN contact_publication INTEGER NOT NULL "
                "DEFAULT 0 CHECK (contact_publication IN (0, 1))"
            )

        migrate_acceptance_cycles(
            connection,
            SCHEMA_PATH.read_text(encoding="utf-8"),
        )

        connection.commit()
    finally:
        connection.close()

    return database_path


if __name__ == "__main__":
    print(initialize())
