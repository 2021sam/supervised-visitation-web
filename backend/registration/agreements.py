"""Provider agreement and publication consent."""

import hashlib
from contextlib import closing
from pathlib import Path

from backend.registration.database import DATABASE_PATH, connect


VERSION = "1.0"

AGREEMENT_PATH = (
    Path(__file__).resolve().parents[2]
    / "agreements"
    / "provider-agreement.md"
)


def current_agreement():
    content = AGREEMENT_PATH.read_bytes()

    return {
        "version": hashlib.sha256(content).hexdigest(),
        "sha256": hashlib.sha256(content).hexdigest(),
        "text": content.decode("utf-8"),
    }


def is_accepted(db, registration_id, agreement=None):
    agreement = agreement or current_agreement()

    return db.execute(
        """
        SELECT accepted_at
        FROM provider_agreement_acceptances
        WHERE registration_id = ?
          AND acceptance_cycle = (
              SELECT acceptance_cycle
              FROM registrations
              WHERE registration_id = provider_agreement_acceptances.registration_id
          )
          AND agreement_version = ?
          AND agreement_sha256 = ?
          AND agreement_text IS NOT NULL
          AND publication_consent = 1
          AND agreement_text IS NOT NULL
          AND publication_consent = 1
        """,
        (
            registration_id,
            agreement["version"],
            agreement["sha256"],
        ),
    ).fetchone() is not None


def get_agreement(email, database_path=DATABASE_PATH):
    agreement = current_agreement()

    with closing(connect(database_path)) as db:
        profile = db.execute(
            """
            SELECT registration_id, acceptance_cycle
            FROM registrations
            WHERE account_email = ?
              AND status != 'deleted'
            """,
            (email,),
        ).fetchone()

        if profile is None:
            raise ValueError("Save your profile first.")

        return {
            **agreement,
            "accepted": has_accepted_agreement(
                db, profile["registration_id"]
            ),
            "history": agreement_history(
                db, profile["registration_id"]
            ),
        }


def accept_agreement(email, values, database_path=DATABASE_PATH):
    agreement = current_agreement()

    if (
        values.get("agreement_accepted") is not True
        or values.get("publication_consent") is not True
    ):
        raise ValueError("Both acceptances are required.")

    if (
        values.get("version") != agreement["version"]
        or values.get("sha256") != agreement["sha256"]
    ):
        raise ValueError("The agreement has changed. Please reload.")

    with closing(connect(database_path)) as db, db:
        db.execute("BEGIN IMMEDIATE")

        profile = db.execute(
            """
            SELECT registration_id, acceptance_cycle
            FROM registrations
            WHERE account_email = ?
              AND status != 'deleted'
            """,
            (email,),
        ).fetchone()

        if profile is None:
            raise ValueError("Save your profile first.")

        db.execute(
            """
            INSERT INTO provider_agreement_acceptances (
                registration_id,
                acceptance_cycle,
                agreement_version,
                agreement_sha256,
                agreement_text,
                publication_consent
            )
            VALUES (?, ?, ?, ?, ?, 1)
            ON CONFLICT DO UPDATE SET
                agreement_text = excluded.agreement_text,
                publication_consent = 1,
                accepted_at = CURRENT_TIMESTAMP
            WHERE provider_agreement_acceptances.agreement_text IS NULL
            """,
            (
                profile["registration_id"],
                profile["acceptance_cycle"],
                agreement["version"],
                agreement["sha256"],
                agreement["text"],
            ),
        )

    return {**agreement, "accepted": True}



def has_accepted_agreement(db, registration_id):
    """Previously accepted agreements remain valid after edits."""
    return db.execute(
        """
        SELECT 1
        FROM provider_agreement_acceptances
        WHERE registration_id = ?
          AND acceptance_cycle = (
              SELECT acceptance_cycle
              FROM registrations
              WHERE registration_id = provider_agreement_acceptances.registration_id
          )
          AND agreement_text IS NOT NULL
          AND publication_consent = 1
        LIMIT 1
        """,
        (registration_id,),
    ).fetchone() is not None



def agreement_history(db, registration_id):
    """Return the provider's saved contracts."""
    rows = db.execute(
        """
        SELECT agreement_text AS text,
               agreement_sha256 AS sha256,
               accepted_at,
               publication_consent
        FROM provider_agreement_acceptances
        WHERE registration_id = ?
          AND agreement_text IS NOT NULL
        ORDER BY acceptance_cycle DESC, accepted_at DESC
        """,
        (registration_id,),
    ).fetchall()

    return [dict(row) for row in rows]
