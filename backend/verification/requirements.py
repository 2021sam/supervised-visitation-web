"""State-specific professional credential requirements."""

CALIFORNIA_DOCUMENTS = (
    "qualifications_declaration",
    "trustline_registration",
    "mandated_reporter_training",
    "professional_training",
)

STATE_REQUIREMENTS = {
    "CA": CALIFORNIA_DOCUMENTS,
}


def required_documents(state_code):
    """Return known document requirements, or None for manual review."""
    return STATE_REQUIREMENTS.get(state_code.strip().upper())



# SVD administrative qualification policy.
# Separate from provider document upload requirements.

CALIFORNIA_QUALIFICATIONS = (
    "professional_training",
    "mandated_reporter_training",
    "trustline_registration",
    "professional_eligibility",
)

STATE_QUALIFICATIONS = {
    "CA": CALIFORNIA_QUALIFICATIONS,
}


def required_qualifications(
    state_code,
    verification_method,
    provider_type,
):
    """Return required administrative qualification checks."""

    if verification_method not in (
        "court_directory",
        "credential_review",
    ):
        raise ValueError("Unsupported verification method.")

    if provider_type not in ("individual", "agency"):
        raise ValueError("Unsupported provider type.")

    requirements = STATE_QUALIFICATIONS.get(
        state_code.strip().upper()
    )

    if requirements is None:
        return None

    result = list(requirements)

    if verification_method == "credential_review":
        documents = required_documents(state_code) or ()
        result = [
            qualification
            for qualification in result
            if qualification not in documents
        ]

    if provider_type == "agency":
        result.append("agency_authorization")

    return tuple(result)
