"""Server-controlled administrator account authorization."""

import os


def normalize_email(email):
    if not isinstance(email, str):
        return ""

    return email.strip().lower()


def administrator_emails():
    """Return explicitly authorized administrator accounts."""

    configured = os.environ.get(
        "SVD_ADMIN_EMAILS",
        "",
    )

    return frozenset(
        email
        for value in configured.split(",")
        if (email := normalize_email(value))
    )


def is_administrator(email):
    """Check administrator eligibility, not session authorization."""

    normalized = normalize_email(email)

    return bool(
        normalized
        and normalized in administrator_emails()
    )
