"""Private administrative professional qualification checks."""

from contextlib import closing

from backend.verification.review_revision import (
    validate_review_revision,
)
from datetime import date, datetime, timezone

from backend.registration.database import DATABASE_PATH, connect


QUALIFICATION_TYPES = {
    "professional_training",
    "mandated_reporter_training",
    "trustline_registration",
    "qualifications_declaration",
    "professional_eligibility",
    "agency_authorization",
}

QUALIFICATION_STATUSES = {
    "confirmed",
    "failed",
    "inconclusive",
    "not_applicable",
}


def required_text(value, label):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} is required.")

    return value.strip()


def validate_expiration(value):
    if value is None:
        return None

    if not isinstance(value, str):
        raise ValueError("Invalid qualification expiration date.")

    try:
        expiration = date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(
            "Invalid qualification expiration date."
        ) from exc

    if expiration.isoformat() != value:
        raise ValueError(
            "Use YYYY-MM-DD for qualification expiration."
        )

    if expiration < datetime.now(timezone.utc).date():
        raise ValueError(
            "Qualification expiration date has passed."
        )

    return value


def record_qualification_check(
    verification_id,
    *,
    expected_submission_revision,
    qualification_type,
    status,
    reviewed_by,
    review_notes,
    evidence_reference=None,
    valid_until=None,
    database_path=DATABASE_PATH,
):
    """Record an administrative qualification decision."""

    if qualification_type not in QUALIFICATION_TYPES:
        raise ValueError("Unsupported qualification type.")

    if status not in QUALIFICATION_STATUSES:
        raise ValueError("Invalid qualification status.")

    reviewed_by = required_text(
        reviewed_by,
        "Reviewer",
    )

    if not isinstance(review_notes, str) or not review_notes.strip():
        raise ValueError("Review notes are required.")

    review_notes = review_notes.strip()

    if evidence_reference is not None:
        evidence_reference = required_text(
            evidence_reference,
            "Evidence reference",
        )

    if status in ("confirmed", "not_applicable"):
        if not evidence_reference:
            raise ValueError("Evidence reference is required.")

    if status != "confirmed" and valid_until is not None:
        raise ValueError(
            "Only confirmed qualifications may have an expiration."
        )

    valid_until = validate_expiration(valid_until)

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

        validate_review_revision(
            db,
            application,
            expected_submission_revision,
        )

        if application["status"] != "pending":
            raise ValueError(
                "Application must be pending review."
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

        if profile["state_code"] != application["state_code"]:
            raise ValueError(
                "Provider and application states do not match."
            )

        if (
            qualification_type == "agency_authorization"
            and profile["provider_type"] != "agency"
        ):
            raise ValueError(
                "Agency authorization requires an agency profile."
            )

        cursor = db.execute("""
            INSERT INTO verification_qualification_checks (
                verification_id,
                submission_revision,
                qualification_type,
                status,
                evidence_reference,
                valid_until,
                reviewed_by,
                review_notes
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            verification_id,
            application["submission_revision"],
            qualification_type,
            status,
            evidence_reference,
            valid_until,
            reviewed_by,
            review_notes,
        ))

        row = db.execute("""
            SELECT *
            FROM verification_qualification_checks
            WHERE qualification_check_id = ?
        """, (cursor.lastrowid,)).fetchone()

        return dict(row)


def list_qualification_checks(
    verification_id,
    database_path=DATABASE_PATH,
):
    """Return complete administrative qualification history."""

    with closing(connect(database_path)) as db:
        rows = db.execute("""
            SELECT *
            FROM verification_qualification_checks
            WHERE verification_id = ?
            ORDER BY qualification_check_id
        """, (verification_id,)).fetchall()

        return [dict(row) for row in rows]


def latest_qualification_checks(
    verification_id,
    database_path=DATABASE_PATH,
):
    """Return the latest decision for each qualification."""

    with closing(connect(database_path)) as db:
        rows = db.execute("""
            SELECT *
            FROM verification_qualification_checks
            WHERE verification_id = ?
            ORDER BY qualification_check_id
        """, (verification_id,)).fetchall()

        return {
            row["qualification_type"]: dict(row)
            for row in rows
        }
