"""Save and retrieve reusable client inquiries."""

import json
from contextlib import closing

from backend.inquiry.database import DATABASE_PATH, connect
from backend.inquiry.fields import validate_fields


def get_inquiry(email, database_path=DATABASE_PATH):
    email = email.strip().lower()

    with closing(connect(database_path)) as db:
        row = db.execute("""
            SELECT
                i.inquiry_id,
                i.client_id,
                i.form_data,
                i.created_at,
                i.updated_at
            FROM visitation_inquiries i
            JOIN clients c ON c.client_id = i.client_id
            WHERE c.email = ?
        """, (email,)).fetchone()

    if row is None:
        return None

    inquiry = dict(row)
    inquiry["form_data"] = json.loads(inquiry["form_data"])
    return inquiry


def save_inquiry(email, values, database_path=DATABASE_PATH):
    email = email.strip().lower()

    if not email:
        raise ValueError("Verified email is required.")

    cleaned = validate_fields(values)
    form_data = json.dumps(
        cleaned,
        ensure_ascii=False,
        sort_keys=True,
    )

    with closing(connect(database_path)) as db, db:
        db.execute("""
            INSERT INTO clients (email)
            VALUES (?)
            ON CONFLICT(email) DO NOTHING
        """, (email,))

        client = db.execute("""
            SELECT client_id
            FROM clients
            WHERE email = ?
        """, (email,)).fetchone()

        db.execute("""
            INSERT INTO visitation_inquiries (
                client_id,
                form_data
            )
            VALUES (?, ?)
            ON CONFLICT(client_id) DO UPDATE SET
                form_data = excluded.form_data,
                updated_at = CURRENT_TIMESTAMP
            WHERE visitation_inquiries.form_data
                != excluded.form_data
        """, (client["client_id"], form_data))

    return get_inquiry(email, database_path)
