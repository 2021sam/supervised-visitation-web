"""Control access to visitation intake."""

import json
from backend.inquiry.fields import (
    FIELD_GROUPS,
    YES_NO_UNKNOWN_FIELDS as INQUIRY_YES_NO_UNKNOWN_FIELDS,
)
from backend.intake.fields import (
    FIELD_GROUPS as INTAKE_FIELDS,
    YES_NO_UNKNOWN_FIELDS,
    CHECKBOX_FIELDS,
)
from contextlib import closing

from backend.inquiry.database import connect as connect_inquiry
from backend.intake.database import connect
from backend.intake.authorization import get_submission


def read_intake(submission_id, email):
    email = email.strip().lower()

    with closing(connect_inquiry()) as db:
        row = db.execute("""
            SELECT s.*, c.email AS client_email
            FROM inquiry_submissions s
            JOIN visitation_inquiries i
                ON i.inquiry_id = s.inquiry_id
            JOIN clients c ON c.client_id = i.client_id
            WHERE s.submission_id = ?
        """, (submission_id,)).fetchone()

    if row is None:
        raise ValueError("Intake not available.")

    with closing(connect()) as db:
        authorization = db.execute("""
            SELECT *
            FROM intake_authorizations
            WHERE submission_id = ?
        """, (submission_id,)).fetchone()

    if email == row["recipient_email"].strip().lower():
        get_submission(submission_id, email)
        role = "supervisor"
    elif email == row["client_email"].strip().lower() and authorization:
        role = "client"
    else:
        raise ValueError("Intake not available.")

    values = json.loads(row["form_snapshot"])
    values.pop("requester_email", None)

    with closing(connect()) as db:
        submitted = db.execute("""
            SELECT *
            FROM intake_submissions
            WHERE submission_id = ?
        """, (submission_id,)).fetchone()

    if submitted is not None:
        values = json.loads(submitted["form_snapshot"])

    elif role == "client":
        with closing(connect()) as db:
            draft = db.execute("""
                SELECT form_data
                FROM intake_forms
                WHERE submission_id = ?
            """, (submission_id,)).fetchone()

        if draft is not None:
            values = json.loads(draft["form_data"])

    return {
        "submission_id": submission_id,
        "role": role,
        "client_email": row["client_email"],
        "submitted": submitted is not None,
        "submitted_at": (
            submitted["submitted_at"]
            if submitted is not None else None
        ),
        "submission_email_sent": bool(
            submitted and submitted["notified_at"]
        ),
        "authorized": authorization is not None,
        "email_sent": bool(
            authorization and authorization["notified_at"]
        ),
        "fields": (
            INTAKE_FIELDS if role == "client" or submitted is not None
            else FIELD_GROUPS
        ),
        "yes_no_unknown_fields": (
            sorted(YES_NO_UNKNOWN_FIELDS)
            if role == "client" or submitted is not None
            else sorted(INQUIRY_YES_NO_UNKNOWN_FIELDS)
        ),
        "checkbox_fields": (
            sorted(CHECKBOX_FIELDS)
            if role == "client" or submitted is not None else []
        ),
        "form_data": values,
    }
