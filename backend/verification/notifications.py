"""Administrator notifications for professional verification."""

import logging
import os
from urllib.parse import urlencode

from backend.email.sender import send_email
from backend.administration.review_tokens import issue_review_token


logger = logging.getLogger(__name__)


PATHWAY_LABELS = {
    "yes": "Official court directory verification",
    "no": "Manual credential review",
    "unsure": "Court directory assistance",
}


def notify_admin_of_submission(
    verification_id: int,
    state_code: str,
    court_listed: str,
) -> bool:
    """Notify the administrator without affecting the application."""

    recipient = os.environ.get("SVD_ADMIN_EMAIL", "").strip()

    if not recipient:
        logger.warning("SVD_ADMIN_EMAIL is not configured.")
        return False

    pathway = PATHWAY_LABELS.get(
        court_listed,
        "Individual professional review",
    )

    subject = (
        f"SVD - Professional Verification Request #{verification_id}"
    )

    try:
        origin = os.environ.get("AUTH_BASE_URL", "").rstrip("/")

        if origin != "https://supervisedvisitproviders.com":
            raise ValueError("Invalid administrator review origin.")

        token = issue_review_token(recipient, verification_id)

        review_url = (
            f"{origin}/admin#"
            + urlencode({"token": token})
        )

        body = (
            "Supervised Visitation Directory\n\n"
            "A provider has submitted an application "
            "for professional verification.\n\n"
            f"Application ID: {verification_id}\n"
            f"State: {state_code}\n"
            f"Verification pathway: {pathway}\n"
            "Status: Pending review\n\n"
            "REVIEW APPLICATION:\n"
            f"{review_url}\n\n"
            "Click the link to automatically sign in "
            "and open this application.\n\n"
            "Open this link on your private SVD administrator computer.\n"
            "This secure link expires after 24 hours "
            "and can only be used once.\n"
            "Do not forward this email.\n\n"
            "No confidential credential documents "
            "are attached to this notification."
        )

        send_email(recipient, subject, body)

    except Exception:
        logger.error(
            "Administrator notification failed "
            "for verification application %s.",
            verification_id,
        )
        return False

    return True
