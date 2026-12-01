"""Submit provider verification applications for professional review."""

from contextlib import closing

from backend.registration.database import DATABASE_PATH, connect
from backend.registration.status import validate_publication
from backend.verification.applications import get_application
from backend.verification.requirements import required_documents


SUBMITTABLE_STATUSES = {
    "draft",
    "additional_information_required",
}


def validate_credentials(db, application):
    if application["court_listed"] != "no":
        return

    requirements = required_documents(
        application["state_code"]
    )

    if requirements is None:
        # States without configured requirements receive
        # individual administrative review.
        return

    rows = db.execute("""
        SELECT document_type, status
        FROM verification_documents
        WHERE verification_id = ?
    """, (
        application["verification_id"],
    )).fetchall()

    available = {
        row["document_type"]
        for row in rows
        if row["status"] in ("pending", "accepted")
    }

    missing = [
        document_type
        for document_type in requirements
        if document_type not in available
    ]

    if missing:
        raise ValueError(
            "Upload the following credential documents: "
            + ", ".join(
                item.replace("_", " ")
                for item in missing
            )
        )


def submit_application(email, database_path=DATABASE_PATH):
    email = email.strip().lower()

    if not email:
        raise ValueError("Verified account email is required.")

    with closing(connect(database_path)) as db, db:
        db.execute("BEGIN IMMEDIATE")

        application = db.execute("""
            SELECT *
            FROM provider_verifications
            WHERE account_email = ?
        """, (email,)).fetchone()

        if application is None:
            raise ValueError(
                "Save your verification selection first."
            )

        if application["status"] not in SUBMITTABLE_STATUSES:
            raise ValueError(
                "This verification application cannot be submitted."
            )

        profile = db.execute("""
            SELECT *
            FROM registrations
            WHERE account_email = ?
        """, (email,)).fetchone()

        if profile is None:
            raise ValueError("Save your provider profile first.")

        if profile["status"] == "deleted":
            raise ValueError("This profile has been deleted.")

        validate_publication(profile)

        if profile["state_code"] != application["state_code"]:
            raise ValueError(
                "Your verification state must match "
                "your registration state."
            )

        validate_credentials(db, application)

        db.execute("""
            UPDATE provider_verifications
            SET status = 'pending',
                submission_revision = submission_revision + 1,
                submitted_at = CURRENT_TIMESTAMP,
                updated_at = CURRENT_TIMESTAMP
            WHERE verification_id = ?
        """, (
            application["verification_id"],
        ))

    return get_application(email, database_path)
