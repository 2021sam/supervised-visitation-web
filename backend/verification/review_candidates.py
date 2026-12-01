"""Private acquisition candidate lookup for administrative review."""

from backend.registration.database import DATABASE_PATH
from backend.importers.supervisors import SOURCE

from backend.verification.review_queue import (
    get_review_details,
)

from backend.verification.acquisition_matching import (
    find_acquisition_candidates,
)


def get_review_candidates(
    verification_id,
    *,
    database_path=DATABASE_PATH,
    source_path=SOURCE,
):
    """Find private candidates for a pending court directory review."""

    details = get_review_details(
        verification_id,
        database_path=database_path,
    )

    if details is None:
        raise ValueError(
            "Verification application not found."
        )

    application = details["application"]
    profile = details["profile"]

    if application["status"] != "pending":
        raise ValueError(
            "Application must be pending review."
        )

    if application["court_listed"] not in ("yes", "unsure"):
        raise ValueError(
            "Application is not using court directory review."
        )

    if profile is None or profile["status"] == "deleted":
        raise ValueError(
            "Provider profile not found."
        )

    if profile["state_code"] != application["state_code"]:
        raise ValueError(
            "Provider and application states do not match."
        )

    candidates = find_acquisition_candidates(
        profile,
        source_path=source_path,
    )

    return {
        "verification_id": verification_id,
        "status": "unverified_candidates",
        "candidate_count": len(candidates),
        "candidates": candidates,
    }
