"""Revoke authentication credentials for a closed account."""

import time
from contextlib import closing

from backend.auth.database import DATABASE_PATH, connect


def revoke_account_credentials(email, database_path=DATABASE_PATH):
    email = email.strip().lower()
    now = int(time.time())

    with closing(connect(database_path)) as db, db:
        db.execute("BEGIN IMMEDIATE")

        db.execute("""
            UPDATE sessions
            SET revoked_at = ?
            WHERE email = ?
              AND revoked_at IS NULL
        """, (now, email))

        db.execute("""
            UPDATE verification_tokens
            SET consumed_at = ?
            WHERE email = ?
              AND consumed_at IS NULL
        """, (now, email))
