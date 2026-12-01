"""Read and save provider verification applications."""

import re

from contextlib import closing
from urllib.parse import urlsplit

from backend.registration.database import DATABASE_PATH, connect


PATHS = {"yes", "no", "unsure"}


def validate_selection(court_listed, state_code, court_directory_url=None):
    if court_listed not in PATHS:
        raise ValueError("Select a verification pathway.")

    if not isinstance(state_code, str):
        raise ValueError("Select a valid state.")

    state_code = state_code.strip().upper()

    if not re.fullmatch(r"[A-Z]{2}", state_code):
        raise ValueError("Select a valid state.")

    if court_directory_url is not None:
        if not isinstance(court_directory_url, str):
            raise ValueError("Invalid court directory link.")

        court_directory_url = court_directory_url.strip() or None

    if court_listed != "yes":
        court_directory_url = None

    if court_directory_url:
        try:
            parsed = urlsplit(court_directory_url)

            valid = (
                len(court_directory_url) <= 2048
                and parsed.scheme in ("http", "https")
                and parsed.hostname
                and not parsed.username
                and not parsed.password
                and not any(c.isspace() for c in court_directory_url)
            )
        except ValueError:
            valid = False

        if not valid:
            raise ValueError("Enter a valid court directory link.")

    return court_listed, state_code, court_directory_url


def get_application(email, database_path=DATABASE_PATH):
    email = email.strip().lower()

    with closing(connect(database_path)) as db:
        row = db.execute("""
            SELECT
                court_listed,
                court_directory_url,
                court_validation_result,
                submission_revision,
                state_code,
                status,
                submitted_at,
                approved_at,
                expires_at,
                EXISTS (
                    SELECT 1
                    FROM verification_court_evidence e
                    WHERE e.verification_id =
                        provider_verifications.verification_id
                      AND e.submission_revision =
                        provider_verifications.submission_revision
                      AND e.confirmed_at >=
                        provider_verifications.submitted_at
                ) AS court_confirmed,
                CASE
                    WHEN status IN (
                        'additional_information_required',
                        'rejected'
                    )
                    THEN review_notes
                    ELSE NULL
                END AS decision_message
            FROM provider_verifications
            WHERE account_email = ?
        """, (email,)).fetchone()

    return dict(row) if row else None


def save_application(
    email,
    court_listed,
    state_code,
    court_directory_url=None,
    database_path=DATABASE_PATH,
):
    email = email.strip().lower()

    if not email:
        raise ValueError("Verified account email is required.")

    court_listed, state_code, court_directory_url = (
        validate_selection(
            court_listed,
            state_code,
            court_directory_url,
        )
    )

    with closing(connect(database_path)) as db, db:
        db.execute("BEGIN IMMEDIATE")

        existing = db.execute("""
            SELECT *
            FROM provider_verifications
            WHERE account_email = ?
        """, (email,)).fetchone()

        if existing:
            unchanged = (
                existing["court_listed"] == court_listed
                and existing["state_code"] == state_code
                and existing["court_directory_url"]
                    == court_directory_url
            )

            if not unchanged:
                if (
                    existing["status"] == "pending"
                    and existing["court_listed"] == court_listed == "yes"
                    and existing["state_code"] == state_code
                    and court_directory_url
                ):
                    db.execute("""
                        UPDATE provider_verifications
                        SET court_directory_url = ?,
                            submission_revision = submission_revision + 1,
                            submitted_at = CURRENT_TIMESTAMP,
                            updated_at = CURRENT_TIMESTAMP
                        WHERE account_email = ?
                    """, (court_directory_url, email))
                    db.commit()
                    return get_application(email, database_path)

                if existing["status"] not in (
                    "draft",
                    "additional_information_required",
                ):
                    raise ValueError(
                        "Contact us to change your verification application."
                    )

                pathway_changed = (
                    existing["court_listed"] != court_listed
                    or existing["state_code"] != state_code
                )

                if pathway_changed:
                    documents = db.execute("""
                        SELECT 1
                        FROM verification_documents
                        WHERE verification_id = ?
                        LIMIT 1
                    """, (
                        existing["verification_id"],
                    )).fetchone()

                    if documents:
                        raise ValueError(
                            "Contact us before changing your verification "
                            "pathway or state after uploading credentials."
                        )

                db.execute("""
                    UPDATE provider_verifications
                    SET court_listed = ?,
                        state_code = ?,
                        court_directory_url = ?,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE account_email = ?
                """, (
                    court_listed,
                    state_code,
                    court_directory_url,
                    email,
                ))
        else:
            db.execute("""
                INSERT INTO provider_verifications (
                    account_email,
                    court_listed,
                    state_code,
                    court_directory_url
                )
                VALUES (?, ?, ?, ?)
            """, (
                email,
                court_listed,
                state_code,
                court_directory_url,
            ))

    return get_application(email, database_path)
