"""Private administrative identity verification records."""

from contextlib import closing

from backend.verification.review_revision import (
    validate_review_revision,
)

from backend.registration.database import (
    DATABASE_PATH,
    connect,
)

from backend.verification.acquisition_matching import (
    normalize_name,
)


IDENTITY_STATUSES = {
    "verified",
    "failed",
    "inconclusive",
}


def personal_name(first, middle, last):
    """Normalize an individual's personal name."""

    return normalize_name(
        " ".join(
            value or ""
            for value in (first, middle, last)
        )
    )


def record_identity_check(
    verification_id,
    *,
    expected_submission_revision,
    status,
    reviewed_by,
    review_notes,
    verified_first_name=None,
    verified_middle_name=None,
    verified_last_name=None,
    database_path=DATABASE_PATH,
):
    """Record a manual live video identity verification decision."""

    if status not in IDENTITY_STATUSES:
        raise ValueError("Invalid identity verification status.")

    if not isinstance(reviewed_by, str) or not reviewed_by.strip():
        raise ValueError("Reviewer is required.")

    if not isinstance(review_notes, str) or not review_notes.strip():
        raise ValueError("Review notes are required.")

    reviewed_by = reviewed_by.strip()
    review_notes = review_notes.strip()

    names = (
        verified_first_name,
        verified_middle_name,
        verified_last_name,
    )

    if any(
        value is not None and not isinstance(value, str)
        for value in names
    ):
        raise ValueError("Invalid verified name.")

    verified_first_name, verified_middle_name, verified_last_name = (
        (value or "").strip() or None
        for value in names
    )

    if status == "verified":
        if not verified_first_name or not verified_last_name:
            raise ValueError(
                "Verified first and last names are required."
            )
    else:
        verified_first_name = None
        verified_middle_name = None
        verified_last_name = None

    with closing(connect(database_path)) as db:
        with db:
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
                raise ValueError(
                    "Provider profile not found."
                )

            if profile["state_code"] != application["state_code"]:
                raise ValueError(
                    "Provider and application states do not match."
                )

            if status == "verified":
                registered_name = personal_name(
                    profile["first_name"],
                    profile["middle_name"],
                    profile["last_name"],
                )

                confirmed_name = personal_name(
                    verified_first_name,
                    verified_middle_name,
                    verified_last_name,
                )

                if (
                    not profile["first_name"]
                    or not profile["last_name"]
                    or not confirmed_name
                    or registered_name != confirmed_name
                ):
                    raise ValueError(
                        "Verified name does not match provider identity."
                    )

            cursor = db.execute("""
                INSERT INTO verification_identity_checks (
                    verification_id,
                    submission_revision,
                    method,
                    status,
                    verified_first_name,
                    verified_middle_name,
                    verified_last_name,
                    reviewed_by,
                    review_notes
                )
                VALUES (?, ?, 'manual_video', ?, ?, ?, ?, ?, ?)
            """, (
                verification_id,
                application["submission_revision"],
                status,
                verified_first_name,
                verified_middle_name,
                verified_last_name,
                reviewed_by,
                review_notes,
            ))

            result = db.execute("""
                SELECT *
                FROM verification_identity_checks
                WHERE identity_check_id = ?
            """, (cursor.lastrowid,)).fetchone()

            return dict(result)


def list_identity_checks(
    verification_id,
    database_path=DATABASE_PATH,
):
    """Return private historical identity verification attempts."""

    with closing(connect(database_path)) as db:
        rows = db.execute("""
            SELECT *
            FROM verification_identity_checks
            WHERE verification_id = ?
            ORDER BY identity_check_id
        """, (verification_id,)).fetchall()

        return [dict(row) for row in rows]


def latest_identity_check(
    verification_id,
    database_path=DATABASE_PATH,
):
    """Return the most recent recorded identity decision."""

    with closing(connect(database_path)) as db:
        row = db.execute("""
            SELECT *
            FROM verification_identity_checks
            WHERE verification_id = ?
            ORDER BY identity_check_id DESC
            LIMIT 1
        """, (verification_id,)).fetchone()

        return dict(row) if row else None
