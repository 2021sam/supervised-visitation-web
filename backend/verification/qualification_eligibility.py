"""Validate mandatory professional qualification decisions."""

from datetime import date, datetime, timezone

from backend.verification.requirements import required_qualifications


def validate_qualification_eligibility(
    db,
    application,
    profile,
    verification_method,
):
    """Return qualification evidence required for final approval."""

    if not db.in_transaction:
        raise ValueError("An active database transaction is required.")

    if application["status"] not in ("pending", "revoked"):
        raise ValueError("Application must be pending review.")

    if profile["status"] == "deleted":
        raise ValueError("Provider profile not found.")

    if profile["account_email"] != application["account_email"]:
        raise ValueError("Provider and application accounts do not match.")

    if profile["state_code"] != application["state_code"]:
        raise ValueError("Provider and application states do not match.")

    requirements = required_qualifications(
        application["state_code"],
        verification_method,
        profile["provider_type"],
    )

    if requirements is None:
        raise ValueError(
            "Professional qualification policy is not configured."
        )

    revision = application["submission_revision"]

    if revision <= 0:
        raise ValueError(
            "A valid application submission revision is required."
        )

    submitted_at = application["submitted_at"]

    if not submitted_at:
        raise ValueError("Application submission date is required.")

    rows = db.execute("""
        SELECT *
        FROM verification_qualification_checks
        WHERE verification_id = ?
        ORDER BY qualification_check_id
    """, (application["verification_id"],)).fetchall()

    latest = {
        row["qualification_type"]: row
        for row in rows
    }

    today = datetime.now(timezone.utc).date()
    confirmed = {}

    for qualification_type in requirements:
        label = qualification_type.replace("_", " ")
        check = latest.get(qualification_type)

        if check is None:
            raise ValueError(
                f"Missing qualification confirmation: {label}."
            )

        if check["status"] != "confirmed":
            raise ValueError(
                f"Qualification is not confirmed: {label}."
            )

        if not (check["evidence_reference"] or "").strip():
            raise ValueError(
                f"Qualification evidence is required: {label}."
            )

        if (
            check["submission_revision"] != revision
            or check["checked_at"] < submitted_at
        ):
            raise ValueError(
                f"Current qualification confirmation required: {label}."
            )

        valid_until = check["valid_until"]

        if valid_until is not None:
            try:
                expiration = date.fromisoformat(valid_until)

                if expiration.isoformat() != valid_until:
                    raise ValueError

            except ValueError as exc:
                raise ValueError(
                    f"Invalid qualification expiration: {label}."
                ) from exc

            if expiration < today:
                raise ValueError(
                    f"Qualification has expired: {label}."
                )

        confirmed[qualification_type] = (
            check["qualification_check_id"]
        )

    return confirmed
