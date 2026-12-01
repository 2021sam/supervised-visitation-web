"""Single-use administrator application review links."""

import re
import time
from contextlib import closing

from backend.auth.database import DATABASE_PATH, connect
from backend.auth.tokens import generate_token, hash_token
from backend.administration.allowlist import (
    is_administrator,
    normalize_email,
)


TOKEN_LIFETIME_SECONDS = 24 * 60 * 60
TOKEN_PATTERN = re.compile(r"^[A-Za-z0-9_-]{43}$")


def issue_review_token(
    email,
    verification_id,
    database_path=DATABASE_PATH,
):
    email = normalize_email(email)

    if not is_administrator(email):
        raise ValueError("Administrator access required.")

    if type(verification_id) is not int or verification_id <= 0:
        raise ValueError("Invalid application ID.")

    token = generate_token()
    now = int(time.time())

    with closing(connect(database_path)) as db:
        with db:
            db.execute("""
                INSERT INTO administrator_review_tokens (
                    token_hash,
                    email,
                    verification_id,
                    created_at,
                    expires_at
                )
                VALUES (?, ?, ?, ?, ?)
            """, (
                hash_token(token),
                email,
                verification_id,
                now,
                now + TOKEN_LIFETIME_SECONDS,
            ))

    return token


def consume_review_token(
    token,
    database_path=DATABASE_PATH,
):
    if not isinstance(token, str):
        return None

    if not TOKEN_PATTERN.fullmatch(token):
        return None

    digest = hash_token(token)

    with closing(connect(database_path)) as db:
        with db:
            db.execute("BEGIN IMMEDIATE")
            now = int(time.time())

            row = db.execute("""
                SELECT email, verification_id
                FROM administrator_review_tokens
                WHERE token_hash = ?
                  AND consumed_at IS NULL
                  AND expires_at > ?
            """, (digest, now)).fetchone()

            if row is None:
                return None

            if not is_administrator(row["email"]):
                return None

            db.execute("""
                UPDATE administrator_review_tokens
                SET consumed_at = ?
                WHERE token_hash = ?
            """, (now, digest))

            return {
                "email": row["email"],
                "verification_id": row["verification_id"],
            }
