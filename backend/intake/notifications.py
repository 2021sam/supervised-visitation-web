"""Send authorized intake invitations."""

from contextlib import closing
from backend.inquiry.database import connect as connect_inquiry

from backend.email.sender import send_email
from backend.inquiry.delivery_lock import delivery_lock
from backend.intake.database import DATABASE_PATH, connect
from backend.intake.authorization import (
    get_submission,
    authorize_intake,
)


def notify_client(submission_id, supervisor_email):
    with delivery_lock(DATABASE_PATH, submission_id):
        submission = get_submission(
            submission_id, supervisor_email
        )

        authorization = authorize_intake(
            submission_id, supervisor_email
        )

        if authorization["notified_at"]:
            return True

        url = (
            "https://supervisedvisitproviders.com"
            f"/intake?submission_id={submission_id}"
        )

        send_email(
            submission["client_email"],
            "Visitation Intake Invitation",
            "Supervised Visitation Directory\n\n"
            "Your Supervisor has authorized you "
            "to complete the Intake Form.\n\n"
            f"{url}\n\n"
            "Sign in using your verified email address.\n\n"
            "This invitation does not constitute "
            "acceptance of your case.",
        )

        with closing(connect()) as db, db:
            db.execute("""
                UPDATE intake_authorizations
                SET notified_at = CURRENT_TIMESTAMP
                WHERE submission_id = ?
            """, (submission_id,))

        return True


def notify_supervisor(submission_id, client_email):
    from backend.intake.access import read_intake

    with delivery_lock(DATABASE_PATH, submission_id):
        intake = read_intake(submission_id, client_email)

        if intake["role"] != "client" or not intake["submitted"]:
            raise PermissionError("Intake submission required.")

        if intake["submission_email_sent"]:
            return True

        with closing(connect_inquiry()) as db:
            recipient = db.execute("""
                SELECT recipient_email
                FROM inquiry_submissions
                WHERE submission_id = ?
            """, (submission_id,)).fetchone()

        if recipient is None:
            raise ValueError("Inquiry not available.")

        get_submission(
            submission_id, recipient["recipient_email"]
        )

        url = (
            "https://supervisedvisitproviders.com"
            f"/intake?submission_id={submission_id}"
        )

        send_email(
            recipient["recipient_email"],
            "Visitation Intake Submitted",
            "Supervised Visitation Directory\n\n"
            "Your client has submitted the Intake Form.\n\n"
            "Sign in to review the submitted information:\n\n"
            f"{url}\n\n"
            "Intake submission does not constitute "
            "acceptance of the case.",
        )

        with closing(connect()) as db, db:
            db.execute("""
                UPDATE intake_submissions
                SET notified_at = CURRENT_TIMESTAMP
                WHERE submission_id = ?
            """, (submission_id,))

        return True
