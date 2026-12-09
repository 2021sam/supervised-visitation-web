"""Submit completed client intake information."""

import json
from contextlib import closing

from backend.intake.database import connect
from backend.intake.access import read_intake
from backend.intake.fields import validate_fields


def submit_intake(submission_id, email, values):
    intake = read_intake(submission_id, email)

    if intake["role"] != "client":
        raise PermissionError("Only the client may submit Intake.")

    cleaned = validate_fields(values)

    if cleaned.get("reporting_ack") != "Yes":
        raise ValueError(
            "Mandatory reporting acknowledgment is required."
        )

    if cleaned.get("intake_consent") != "Yes":
        raise ValueError("Client consent is required.")

    snapshot = json.dumps(
        cleaned,
        ensure_ascii=False,
        sort_keys=True,
    )

    with closing(connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")

        existing = db.execute("""
            SELECT form_snapshot
            FROM intake_submissions
            WHERE submission_id = ?
        """, (submission_id,)).fetchone()

        if existing is not None:
            if existing["form_snapshot"] != snapshot:
                raise ValueError("Intake has already been submitted.")

            return submission_id

        db.execute("""
            INSERT INTO intake_forms (
                submission_id,
                form_data
            )
            VALUES (?, ?)
            ON CONFLICT(submission_id) DO UPDATE SET
                form_data = excluded.form_data,
                updated_at = CURRENT_TIMESTAMP
        """, (submission_id, snapshot))

        db.execute("""
            INSERT INTO intake_submissions (
                submission_id,
                form_snapshot
            )
            VALUES (?, ?)
        """, (submission_id, snapshot))

    return submission_id
