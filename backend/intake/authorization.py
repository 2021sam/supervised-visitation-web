"""Authorize intake from an existing visitation inquiry."""

from contextlib import closing

from backend.inquiry.database import connect as connect_inquiry
from backend.inquiry.submissions import resolve_recipient
from backend.intake.database import connect


def get_submission(submission_id, email):
    email = email.strip().lower()

    with closing(connect_inquiry()) as db:
        row = db.execute("""
            SELECT s.*, c.email AS client_email
            FROM inquiry_submissions s
            JOIN visitation_inquiries i
                ON i.inquiry_id = s.inquiry_id
            JOIN clients c ON c.client_id = i.client_id
            WHERE s.submission_id = ?
              AND s.recipient_email = ? COLLATE NOCASE
        """, (submission_id, email)).fetchone()

    if row is None:
        raise ValueError("Inquiry not found.")

    recipient = resolve_recipient(-row["registration_id"])

    if recipient["account_email"].strip().lower() != email:
        raise ValueError("Supervisor account has changed.")

    return dict(row)


def authorize_intake(submission_id, email):
    get_submission(submission_id, email)

    with closing(connect()) as db, db:
        db.execute("""
            INSERT INTO intake_authorizations (submission_id)
            VALUES (?)
            ON CONFLICT(submission_id) DO NOTHING
        """, (submission_id,))

        row = db.execute("""
            SELECT *
            FROM intake_authorizations
            WHERE submission_id = ?
        """, (submission_id,)).fetchone()

    return dict(row)
