"""Administrator notifications for professional verification."""

import logging
import os

from backend.email.sender import send_email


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
        logger.warning(
            "SVD_ADMIN_EMAIL is not configured."
        )
        return False

    pathway = PATHWAY_LABELS.get(
        court_listed,
        "Individual professional review",
    )

    subject = (
        f"SVD - Professional Verification Request #{verification_id}"
    )

    body = (
        "Supervised Visitation Directory\n\n"
        "A provider has submitted an application "
        "for professional verification.\n\n"
        f"Application ID: {verification_id}\n"
        f"State: {state_code}\n"
        f"Verification pathway: {pathway}\n"
        "Status: Pending review\n\n"
        "Review this application using the private "
        "SVD administration system.\n\n"
        "Terminal command:\n"
        "cd ~/apps/supervised-visitation-web\n"
        ".venv/bin/python -m backend.verification.admin "
        f"show {verification_id}\n\n"
        "No confidential credential documents "
        "are attached to this notification."
    )

    try:
        send_email(recipient, subject, body)
    except Exception:
        logger.error(
            "Administrator notification failed "
            "for verification application %s.",
            verification_id,
        )
        return False

    return True
