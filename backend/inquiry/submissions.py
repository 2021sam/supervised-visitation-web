"""Record individual visitation inquiry submissions."""

import json
from contextlib import closing

from backend.inquiry.database import DATABASE_PATH, connect
from backend.inquiry.fields import validate_fields
from backend.inquiry.rate_limits import check_inquiry_limits
from backend.publication.registrations import read_registrations


def resolve_recipient(supervisor_id):
    if type(supervisor_id) is not int or supervisor_id >= 0:
        raise ValueError("Invalid Supervisor.")

    for registration in read_registrations():
        if registration["registration_id"] == -supervisor_id:
            if not registration.get("credentialed"):
                raise ValueError(
                    "This Supervisor is not credentialed."
                )
            return registration

    raise ValueError("Supervisor is no longer available.")


def create_submission(
    email,
    supervisor_id,
    consent,
    database_path=DATABASE_PATH,
    *,
    form_data=None,
):
    if consent is not True:
        raise ValueError("Consent to share is required.")

    email = email.strip().lower()

    if not email:
        raise ValueError("Verified email is required.")

    recipient = resolve_recipient(supervisor_id)

    with closing(connect(database_path)) as db, db:
        db.execute("BEGIN IMMEDIATE")

        inquiry = db.execute("""
            SELECT i.inquiry_id, i.form_data
            FROM visitation_inquiries i
            JOIN clients c ON c.client_id = i.client_id
            WHERE c.email = ?
        """, (email,)).fetchone()

        if inquiry is None:
            raise ValueError("Save your inquiry first.")

        snapshot = (
            validate_fields(form_data)
            if form_data is not None
            else json.loads(inquiry["form_data"])
        )

        snapshot["requester_email"] = email

        existing = db.execute("""
            SELECT submission_id
            FROM inquiry_submissions
            WHERE inquiry_id = ?
              AND registration_id = ?
              AND recipient_email = ?
              AND form_snapshot = ?
              AND submitted_at > datetime('now', '-1 day')
            ORDER BY submission_id DESC
            LIMIT 1
        """, (
            inquiry["inquiry_id"],
            recipient["registration_id"],
            recipient["account_email"],
            json.dumps(snapshot, ensure_ascii=False),
        )).fetchone()

        if existing:
            return existing["submission_id"]

        check_inquiry_limits(db, inquiry["inquiry_id"])

        cursor = db.execute("""
            INSERT INTO inquiry_submissions (
                inquiry_id,
                registration_id,
                recipient_email,
                form_snapshot,
                consent_at
            )
            VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)
        """, (
            inquiry["inquiry_id"],
            recipient["registration_id"],
            recipient["account_email"],
            json.dumps(snapshot, ensure_ascii=False),
        ))

        submission_id = cursor.lastrowid

    return submission_id


def mark_notified(submission_id, database_path=DATABASE_PATH):
    with closing(connect(database_path)) as db, db:
        db.execute("""
            UPDATE inquiry_submissions
            SET notified_at = CURRENT_TIMESTAMP
            WHERE submission_id = ?
              AND notified_at IS NULL
        """, (submission_id,))
