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
    "pending",
    "approved",
    "revoked",
    "additional_information_required",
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

    if application["status"] not in PROTECTED_STATUSES:
        return

    changed = [
        field
        for field in PROTECTED_FIELDS
        if field in values
        and values[field] != registration[field]
    ]

    if changed:
        fields = ", ".join(
            field.replace("_", " ")
            for field in changed
        )

        raise ProtectedProfileError(
            "Contact us before changing protected "
            "professional identity information: "
            + fields
        )
