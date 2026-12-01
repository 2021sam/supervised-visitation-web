"""Notify administrators about saved verification submissions."""

import logging

from contextlib import closing

from backend.registration.database import DATABASE_PATH, connect
from backend.verification.notifications import (
    notify_admin_of_submission,
)


logger = logging.getLogger(__name__)


def notify_saved_submission(
    email,
    database_path=DATABASE_PATH,
):
    """Look up a pending application and notify the administrator."""

    try:
        with closing(connect(database_path)) as db:
            application = db.execute("""
                SELECT verification_id, state_code, court_listed
                FROM provider_verifications
                WHERE account_email = ?
                  AND status = 'pending'
            """, (email.strip().lower(),)).fetchone()

        if application is None:
            return False

        return notify_admin_of_submission(
            application["verification_id"],
            application["state_code"],
            application["court_listed"],
        )

    except Exception:
        logger.error(
            "Unable to process verification submission notification."
        )
        return False
