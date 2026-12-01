"""Grant professional approval using validated evidence."""

import json

from contextlib import closing

from backend.verification.review_revision import (
    validate_review_revision,
)

from backend.registration.database import DATABASE_PATH, connect

from backend.verification.approval_eligibility import (
    validate_approval_eligibility,
)
from backend.verification.qualification_eligibility import (
    validate_qualification_eligibility,
)
from backend.verification.credential_eligibility import (
    validate_credential_eligibility,
)
from backend.verification.audit import record_review_event


def approve_application(
    verification_id,
    *,
    expected_submission_revision,
    verification_method,
    reviewed_by,
    notes=None,
    database_path=DATABASE_PATH,
    storage_path=None,
    automatic=False,
):
    """Approve an application and preserve its evidence atomically."""

    if not isinstance(reviewed_by, str) or not reviewed_by.strip():
        raise ValueError("Reviewer identification is required.")

    reviewed_by = reviewed_by.strip()

    if notes is not None:
        if not isinstance(notes, str):
            raise ValueError("Invalid review notes.")

        notes = notes.strip() or None

    with closing(connect(database_path)) as db, db:
        db.execute("BEGIN IMMEDIATE")

        application = db.execute("""
            SELECT *
            FROM provider_verifications
            WHERE verification_id = ?
        """, (verification_id,)).fetchone()

        if application is None:
            raise ValueError(
                "Verification application not found."
            )

        if application["status"] not in ("pending", "revoked"):
            raise ValueError(
                "Application must be pending review."
            )

        validate_review_revision(
            db,
            application,
            expected_submission_revision,
        )

        eligibility = validate_approval_eligibility(
            db,
            application,
            verification_method,
            automatic=automatic,
        )

        profile = db.execute("""
            SELECT *
            FROM registrations
            WHERE account_email = ?
              AND status != 'deleted'
        """, (
            application["account_email"],
        )).fetchone()

        if profile is None:
            raise ValueError("Provider profile not found.")

        qualifications = (
            {} if automatic else validate_qualification_eligibility(
                db, application, profile, verification_method
            )
        )

        credentials = []

        if verification_method == "credential_review":
            credentials = validate_credential_eligibility(
                db,
                application,
                storage_path,
            )

        event_id = record_review_event(
            db,
            verification_id,
            "application_approved",
            application["status"],
            "approved",
            reviewed_by,
            notes,
        )

        event = db.execute("""
            SELECT created_at
            FROM verification_review_events
            WHERE event_id = ?
        """, (event_id,)).fetchone()

        approved_at = event["created_at"]

        cursor = db.execute("""
            INSERT INTO verification_approvals (
                verification_id,
                submission_revision,
                verification_method,
                identity_check_id,
                court_evidence_id,
                qualification_evidence_json,
                credential_evidence_json,
                approval_event_id
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            verification_id,
            expected_submission_revision,
            verification_method,
            eligibility["identity_check_id"],
            eligibility["court_evidence_id"],
            json.dumps(qualifications, sort_keys=True),
            json.dumps(credentials, sort_keys=True),
            event_id,
        ))

        approval_id = cursor.lastrowid

        updated = db.execute("""
            UPDATE provider_verifications
            SET status = 'approved',
                verification_method = ?,
                verified_source_url = ?,
                reviewed_by = ?,
                review_notes = ?,
                reviewed_at = ?,
                approved_at = ?,
                updated_at = ?
            WHERE verification_id = ?
              AND submission_revision = ?
              AND status IN ('pending', 'revoked')
        """, (
            verification_method,
            eligibility["verified_source_url"],
            reviewed_by,
            notes,
            approved_at,
            approved_at,
            approved_at,
            verification_id,
            expected_submission_revision,
        ))

        if updated.rowcount != 1:
            raise ValueError(
                "Application changed during approval."
            )

        return {
            "approval_id": approval_id,
            "verification_id": verification_id,
            "submission_revision": expected_submission_revision,
            "status": "approved",
            "verification_method": verification_method,
            "verified_source_url": eligibility["verified_source_url"],
            "identity_check_id": eligibility["identity_check_id"],
            "court_evidence_id": eligibility["court_evidence_id"],
            "qualification_evidence": qualifications,
            "credential_evidence": credentials,
            "reviewed_by": reviewed_by,
            "approved_at": approved_at,
            "event_id": event_id,
        }
