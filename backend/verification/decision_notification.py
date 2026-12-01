"""Provider notifications for saved verification decisions."""

import logging
from contextlib import closing

from backend.email.sender import send_email
from backend.registration.database import DATABASE_PATH, connect


logger = logging.getLogger(__name__)

PROFILE_URL = "https://supervisedvisitproviders.com/profile"

MESSAGES = {
    "approved": (
        "SVD - Your Professional Verification Is Approved",
        "Congratulations! Your professional verification "
        "application has been approved.\n\n"
        "Approval does not automatically publish your profile "
        "in our professional directory."
    ),
    "additional_information_required": (
        "SVD - Additional Information Required",
        "We have reviewed your professional verification "
        "application and require additional information "
        "before completing our review."
    ),
    "rejected": (
        "SVD - Professional Verification Update",
        "Your professional verification application has "
        "been reviewed and was not approved."
    ),
}


def notify_saved_decision(
    verification_id: int,
    expected_submission_revision: int,
    decision: str,
    database_path=DATABASE_PATH,
) -> bool:
    """Notify the provider after a successful saved decision."""

    if decision not in MESSAGES:
        return False

    try:
        with closing(connect(database_path)) as db:
            application = db.execute("""
                SELECT account_email
                FROM provider_verifications
                WHERE verification_id = ?
                  AND submission_revision = ?
                  AND status = ?
            """, (
                verification_id,
                expected_submission_revision,
                decision,
            )).fetchone()

        if application is None:
            return False

        subject, message = MESSAGES[decision]

        body = (
            "Supervised Visitation Directory\n\n"
            f"{message}\n\n"
            f"Application ID: {verification_id}\n\n"
            "Sign in to your secure provider profile "
            "to view your application status:\n"
            f"{PROFILE_URL}\n\n"
            "Thank you for your interest in our "
            "professional directory.\n\n"
            "SupervisedVisitProviders.com"
        )

        send_email(
            application["account_email"],
            subject,
            body,
        )

    except Exception:
        logger.error(
            "Provider decision notification failed "
            "for application %s.",
            verification_id,
        )
        return False

    return True
