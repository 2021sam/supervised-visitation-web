"""Email completed visitation inquiries to Supervisors."""

import json
from contextlib import closing

from backend.email.sender import send_email
from backend.inquiry.database import DATABASE_PATH, connect
from backend.inquiry.fields import FIELD_GROUPS
from backend.inquiry.delivery_lock import delivery_lock
from backend.inquiry.submissions import (
    mark_notified,
    resolve_recipient,
)


def build_email(snapshot, submission_id=None):
    lines = [
        "Supervised Visitation Directory",
        "",
        "You have received a new Visitation Inquiry.",
        "",
        "Please contact the client directly.",
        "",
        f"Verified email: {snapshot['requester_email']}",
    ]

    for group, fields in FIELD_GROUPS.items():
        answers = [
            f"{label}: {snapshot[field]}"
            for field, label in fields.items()
            if snapshot.get(field)
        ]

        if answers:
            lines.extend([
                "",
                group.replace("_", " ").title(),
                "-" * 30,
                *answers,
            ])

    lines.extend([
        "",
        "This inquiry is not a formal intake,",
        "service agreement or acceptance of the case.",
        "",
        "https://supervisedvisitproviders.com",
    ])

    if submission_id is not None:
        lines.extend([
            "",
            "Authorize Intake:",
            "https://supervisedvisitproviders.com"
            f"/intake?submission_id={submission_id}",
        ])

    return "\n".join(lines)


def notify_supervisor(
    submission_id,
    client_email,
    database_path=DATABASE_PATH,
):
    with delivery_lock(database_path, submission_id):
        return _notify_supervisor(
            submission_id, client_email, database_path
        )


def _notify_supervisor(
    submission_id,
    client_email,
    database_path,
):
    with closing(connect(database_path)) as db:
        row = db.execute("""
            SELECT s.*
            FROM inquiry_submissions s
            JOIN visitation_inquiries i
                ON i.inquiry_id = s.inquiry_id
            JOIN clients c ON c.client_id = i.client_id
            WHERE s.submission_id = ?
              AND c.email = ?
        """, (
            submission_id,
            client_email.strip().lower(),
        )).fetchone()

    if row is None:
        raise ValueError("Submission not found.")

    if row["notified_at"]:
        return True

    recipient = resolve_recipient(-row["registration_id"])

    if (
        recipient["account_email"].strip().lower()
        != row["recipient_email"].strip().lower()
    ):
        raise ValueError("Supervisor account has changed.")

    snapshot = json.loads(row["form_snapshot"])

    send_email(
        row["recipient_email"],
        "New Visitation Inquiry",
        build_email(snapshot, submission_id),
    )

    mark_notified(submission_id, database_path)

    return True
