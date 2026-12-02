"""Determine account lifecycle and restore closed accounts."""

from contextlib import closing

from backend.registration.database import DATABASE_PATH, connect


def get_account_purpose(email, database_path=DATABASE_PATH):
    with closing(connect(database_path)) as db:
        row = db.execute("""
            SELECT account_status
            FROM registrations
            WHERE account_email = ?
        """, (email.strip().lower(),)).fetchone()

    if row is None:
        return "register"

    if row["account_status"] == "deleted":
        return "restore"

    return "sign_in"


def restore_account(email, database_path=DATABASE_PATH):
    with closing(connect(database_path)) as db, db:
        cursor = db.execute("""
            UPDATE registrations
            SET account_status = 'active',
                acceptance_cycle = acceptance_cycle + 1,
                status = 'hidden',
                contact_publication = 0,
                updated_at = CURRENT_TIMESTAMP
            WHERE account_email = ?
              AND account_status = 'deleted'
        """, (email.strip().lower(),))

        return cursor.rowcount == 1
