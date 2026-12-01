"""Administrative decisions on professional verification applications."""

from contextlib import closing

from backend.verification.review_revision import (
    validate_review_revision,
)

from backend.registration.database import DATABASE_PATH, connect
from backend.verification.audit import (
    APPLICATION_TRANSITIONS,
    record_review_event,
)


REVIEW_DECISIONS = {
    "additional_information_required":
        "additional_information_requested",
    "rejected":
        "application_rejected",
}


def review_application(
    verification_id,
    decision,
    reviewed_by,
    notes=None,
    database_path=DATABASE_PATH,
    *,
    expected_submission_revision,
):
    """Record an application decision and its audit event atomically."""

    if decision not in REVIEW_DECISIONS:
        raise ValueError("Unsupported application review decision.")

    action = REVIEW_DECISIONS[decision]
    previous_status, new_status = APPLICATION_TRANSITIONS[action]

    with closing(connect(database_path)) as db, db:
        db.execute("BEGIN IMMEDIATE")

        application = db.execute("""
            SELECT *
            FROM provider_verifications
            WHERE verification_id = ?
        """, (verification_id,)).fetchone()

        if application is None:
            raise ValueError("Verification application not found.")

        validate_review_revision(
            db,
            application,
            expected_submission_revision,
        )

        if application["status"] != previous_status:
            raise ValueError(
                "This application cannot receive the requested decision."
            )

        event_id = record_review_event(
            db,
            verification_id,
            action,
            previous_status,
            new_status,
            reviewed_by,
            notes,
        )

        db.execute("""
            UPDATE provider_verifications
            SET status = ?,
                reviewed_by = ?,
                review_notes = ?,
                reviewed_at = CURRENT_TIMESTAMP,
                updated_at = CURRENT_TIMESTAMP
            WHERE verification_id = ?
        """, (
            new_status,
            reviewed_by.strip(),
            notes.strip(),
            verification_id,
        ))

        result = db.execute("""
            SELECT
                verification_id,
                account_email,
                status,
                reviewed_by,
                review_notes,
                reviewed_at,
                updated_at
            FROM provider_verifications
            WHERE verification_id = ?
        """, (verification_id,)).fetchone()

        return {
            **dict(result),
            "event_id": event_id,
        }
