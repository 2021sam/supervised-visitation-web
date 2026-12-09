"""Save client intake information."""

import json
from contextlib import closing

from backend.intake.database import connect
from backend.intake.access import read_intake
from backend.intake.fields import validate_fields


def save_intake(submission_id, email, values):
    intake = read_intake(submission_id, email)

    if intake["role"] != "client":
        raise PermissionError("Only the client may edit Intake.")

    cleaned = validate_fields(values)
    form_data = json.dumps(
        cleaned,
        ensure_ascii=False,
        sort_keys=True,
    )

    with closing(connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")

        submitted = db.execute("""
            SELECT 1
            FROM intake_submissions
            WHERE submission_id = ?
        """, (submission_id,)).fetchone()

        if submitted is not None:
            raise PermissionError(
                "Intake has already been submitted."
            )

        db.execute("""
            INSERT INTO intake_forms (
                submission_id,
                form_data
            )
            VALUES (?, ?)
            ON CONFLICT(submission_id) DO UPDATE SET
                form_data = excluded.form_data,
                updated_at = CURRENT_TIMESTAMP
            WHERE intake_forms.form_data
                != excluded.form_data
        """, (submission_id, form_data))

    return read_intake(submission_id, email)
