"""Save contact visibility independently of profile editing."""

from contextlib import closing

from backend.registration.database import DATABASE_PATH, connect
from backend.publication.eligibility import validate_professional_approval


def save_contact_visibility(email, field, visibility,
                            database_path=DATABASE_PATH):
    if field not in ("phone_visibility", "email_visibility"):
        raise ValueError("Invalid contact field.")

    if visibility not in ("public", "verified", "hidden"):
        raise ValueError("Invalid contact visibility.")

    email = email.strip().lower()

    with closing(connect(database_path)) as db, db:
        db.execute("BEGIN IMMEDIATE")

        profile = db.execute("""
            SELECT * FROM registrations
            WHERE account_email = ?
        """, (email,)).fetchone()

        if profile is None or profile["status"] == "deleted":
            raise ValueError("An active account is required.")

        if visibility == "public":
            validate_professional_approval(db, profile)

        if not profile["contact_publication"]:
            db.execute("""
                UPDATE registrations
                SET phone_visibility = 'hidden',
                    email_visibility = 'hidden'
                WHERE account_email = ?
            """, (email,))

        db.execute(f"""
            UPDATE registrations
            SET {field} = ?,
                contact_publication = 1,
                updated_at = CURRENT_TIMESTAMP
            WHERE account_email = ?
        """, (visibility, email))
