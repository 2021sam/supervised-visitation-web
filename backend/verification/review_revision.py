"""Protect administrative decisions against stale submissions."""


def validate_review_revision(
    db,
    application,
    expected_submission_revision,
):
    """Require the intended revision inside the review transaction."""

    if not db.in_transaction:
        raise ValueError(
            "An active database transaction is required."
        )

    if (
        type(expected_submission_revision) is not int
        or expected_submission_revision <= 0
    ):
        raise ValueError(
            "A valid expected submission revision is required."
        )

    if application["submission_revision"] != expected_submission_revision:
        raise ValueError(
            "Application submission revision has changed."
        )
