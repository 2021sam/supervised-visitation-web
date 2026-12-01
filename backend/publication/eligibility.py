"""Centralized professional publication eligibility."""

from datetime import datetime, timezone


class PublicationEligibilityError(ValueError):
    """Provider does not satisfy publication requirements."""


def validate_approval_expiration(expires_at):
    if expires_at is None:
        return

    try:
        expiration = datetime.fromisoformat(expires_at)

        if expiration.tzinfo is None:
            expiration = expiration.replace(
                tzinfo=timezone.utc
            )

    except (TypeError, ValueError) as exc:
        raise PublicationEligibilityError(
            "Professional verification expiration is invalid."
        ) from exc

    if expiration <= datetime.now(timezone.utc):
        raise PublicationEligibilityError(
            "Professional verification has expired."
        )


def validate_professional_approval(db, profile):
    """Require an approved application and its approval snapshot."""

    if profile["status"] == "deleted":
        raise PublicationEligibilityError(
            "This profile has been deleted."
        )

    application = db.execute("""
        SELECT *
        FROM provider_verifications
        WHERE account_email = ?
    """, (profile["account_email"],)).fetchone()

    if application is None:
        raise PublicationEligibilityError(
            "Professional verification is required."
        )

    if application["status"] != "approved":
        raise PublicationEligibilityError(
            "Professional verification approval is required."
        )

    if application["state_code"] != profile["state_code"]:
        raise PublicationEligibilityError(
            "Professional verification jurisdiction has changed."
        )

    if application["submission_revision"] <= 0:
        raise PublicationEligibilityError(
            "Professional verification revision is invalid."
        )

    if not application["approved_at"]:
        raise PublicationEligibilityError(
            "Professional verification approval date is missing."
        )

    validate_approval_expiration(
        application["expires_at"]
    )

    approval = db.execute("""
        SELECT a.approval_id
        FROM verification_approvals a
        JOIN verification_review_events e
          ON e.event_id = a.approval_event_id
        WHERE a.verification_id = ?
          AND a.submission_revision = ?
          AND a.verification_method = ?
          AND e.verification_id = a.verification_id
          AND e.action = 'application_approved'
          AND e.previous_status IN ('pending', 'revoked')
          AND e.new_status = 'approved'
          AND e.created_at = ?
        ORDER BY a.approval_id DESC
        LIMIT 1
    """, (
        application["verification_id"],
        application["submission_revision"],
        application["verification_method"],
        application["approved_at"],
    )).fetchone()

    if approval is None:
        raise PublicationEligibilityError(
            "Professional verification approval evidence is missing."
        )

    return {
        "verification_id": application["verification_id"],
        "approval_id": approval["approval_id"],
        "submission_revision": application["submission_revision"],
        "verification_method": application["verification_method"],
        "approved_at": application["approved_at"],
        "expires_at": application["expires_at"],
    }


def is_credentialed(db, profile):
    """Return whether professional approval is currently valid."""
    try:
        validate_professional_approval(db, profile)
    except PublicationEligibilityError:
        return False

    return True


def validate_publication_eligibility(db, profile):
    """Require listing consent and exclude rejected or revoked applicants."""

    if profile["status"] == "deleted":
        raise PublicationEligibilityError(
            "This profile has been deleted."
        )

    application = db.execute("""
        SELECT status
        FROM provider_verifications
        WHERE account_email = ?
    """, (profile["account_email"],)).fetchone()

    if application and application["status"] in ("rejected", "revoked"):
        raise PublicationEligibilityError(
            "Professional verification status prevents publication."
        )

    from backend.registration.agreements import has_accepted_agreement

    if not has_accepted_agreement(db, profile["registration_id"]):
        raise PublicationEligibilityError(
            "Required provider agreements and publication consent "
            "have not been established."
        )
