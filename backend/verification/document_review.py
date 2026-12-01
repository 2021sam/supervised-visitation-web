"""Administrative decisions on individual professional credentials."""

import hmac
import re

from contextlib import closing

from backend.verification.review_revision import (
    validate_review_revision,
)

from backend.registration.database import DATABASE_PATH, connect
from backend.verification.audit import record_review_event


DECISIONS = {
    "accepted": "document_accepted",
    "rejected": "document_rejected",
}


def review_document(
    verification_id,
    document_id,
    expected_sha256,
    decision,
    reviewed_by,
    notes=None,
    database_path=DATABASE_PATH,
    *,
    expected_submission_revision,
):
    """Record a credential decision and its audit event atomically."""

    if decision not in DECISIONS:
        raise ValueError("Invalid credential review decision.")

    if (
        not isinstance(expected_sha256, str)
        or not re.fullmatch(r"[a-f0-9]{64}", expected_sha256)
    ):
        raise ValueError("Valid reviewed document SHA-256 is required.")

    with closing(connect(database_path)) as db, db:
        db.execute("BEGIN IMMEDIATE")

        application = db.execute("""
            SELECT
                v.status,
                v.submission_revision,
                r.status AS profile_status
            FROM provider_verifications v
            LEFT JOIN registrations r
              ON r.account_email = v.account_email
            WHERE v.verification_id = ?
        """, (verification_id,)).fetchone()

        if application is None:
            raise ValueError("Verification application not found.")

        validate_review_revision(
            db,
            application,
            expected_submission_revision,
        )

        if application["status"] not in (
            "pending", "approved", "revoked"
        ):
            raise ValueError(
                "Application is not available for credential review."
            )

        if application["profile_status"] in (None, "deleted"):
            raise ValueError("An existing provider profile is required.")

        document = db.execute("""
            SELECT
                document_id,
                document_type,
                sha256,
                status
            FROM verification_documents
            WHERE verification_id = ?
              AND document_id = ?
        """, (
            verification_id,
            document_id,
        )).fetchone()

        if document is None:
            raise ValueError("Credential document not found.")

        if not hmac.compare_digest(
            document["sha256"],
            expected_sha256,
        ):
            raise ValueError(
                "The credential has changed. Retrieve and review it again."
            )

        event_id = record_review_event(
            db,
            verification_id,
            DECISIONS[decision],
            document["status"],
            decision,
            reviewed_by,
            notes,
            document_type=document["document_type"],
            document_sha256=document["sha256"],
        )

        db.execute("""
            UPDATE verification_documents
            SET status = ?,
                reviewed_by = ?,
                review_notes = ?,
                reviewed_at = (
                    SELECT created_at
                    FROM verification_review_events
                    WHERE event_id = ?
                )
            WHERE verification_id = ?
              AND document_id = ?
        """, (
            decision,
            reviewed_by.strip(),
            notes.strip() or None if notes is not None else None,
            event_id,
            verification_id,
            document_id,
        ))

        if (
            application["status"] == "approved"
            and decision == "rejected"
        ):
            record_review_event(
                db,
                verification_id,
                "approval_revoked",
                "approved",
                "revoked",
                reviewed_by,
                notes,
            )

            db.execute("""
                UPDATE provider_verifications
                SET status = 'revoked',
                    reviewed_by = ?,
                    review_notes = ?,
                    reviewed_at = CURRENT_TIMESTAMP,
                    updated_at = CURRENT_TIMESTAMP
                WHERE verification_id = ?
            """, (
                reviewed_by.strip(),
                notes,
                verification_id,
            ))

            db.execute("""
                UPDATE registrations
                SET status = 'hidden',
                    updated_at = CURRENT_TIMESTAMP
                WHERE account_email = (
                    SELECT account_email
                    FROM provider_verifications
                    WHERE verification_id = ?
                )
                AND status = 'active'
            """, (verification_id,))

        result = db.execute("""
            SELECT
                document_id,
                verification_id,
                document_type,
                sha256,
                status,
                reviewed_by,
                review_notes,
                reviewed_at
            FROM verification_documents
            WHERE verification_id = ?
              AND document_id = ?
        """, (
            verification_id,
            document_id,
        )).fetchone()

        return {
            **dict(result),
            "event_id": event_id,
        }
