"""Protect provider identity during and after professional review."""

PROTECTED_FIELDS = (
    "first_name",
    "middle_name",
    "last_name",
    "provider_type",
    "business_name",
    "state_code",
    "phone",
    "email",
)

PROTECTED_STATUSES = {
    "approved",
    "revoked",
}


class ProtectedProfileError(ValueError):
    """A protected identity field cannot be changed directly."""


def validate_profile_changes(db, registration, values):
    application = db.execute("""
        SELECT status
        FROM provider_verifications
        WHERE account_email = ?
    """, (registration["account_email"],)).fetchone()

    if application is None:
        return

    changed = [
        field
        for field in (
            PROTECTED_FIELDS + ("county",)
            if application["status"] in (
                "pending", "additional_information_required"
            )
            else PROTECTED_FIELDS
        )
        if field in values
        and values[field] != registration[field]
    ]

    if changed and application["status"] in (
        "pending", "additional_information_required"
    ):
        db.execute("""
            UPDATE provider_verifications
            SET submission_revision = submission_revision + 1,
                updated_at = CURRENT_TIMESTAMP
            WHERE account_email = ?
        """, (registration["account_email"],))
        return

    if changed and application["status"] in PROTECTED_STATUSES:
        fields = ", ".join(
            field.replace("_", " ")
            for field in changed
        )

        raise ProtectedProfileError(
            "Contact us before changing protected "
            "professional identity information: "
            + fields
        )
