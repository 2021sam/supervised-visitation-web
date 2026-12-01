"""Record administrative verification decisions."""

import re


APPLICATION_TRANSITIONS = {
    "additional_information_requested": (
        "pending",
        "additional_information_required",
    ),
    "application_approved": (
        "pending",
        "approved",
    ),
    "application_rejected": (
        "pending",
        "rejected",
    ),
    "approval_revoked": (
        "approved",
        "revoked",
    ),
}

DOCUMENT_ACTIONS = {
    "document_accepted": "accepted",
    "document_rejected": "rejected",
}

DOCUMENT_STATUSES = {
    "pending",
    "accepted",
    "rejected",
}


def record_review_event(
    db,
    verification_id,
    action,
    previous_status,
    new_status,
    reviewed_by,
    notes=None,
    *,
    document_type=None,
    document_sha256=None,
):
    """Insert an audit event within the caller's transaction."""

    if not db.in_transaction:
        raise ValueError("An active database transaction is required.")

    if not isinstance(reviewed_by, str) or not reviewed_by.strip():
        raise ValueError("Reviewer identification is required.")

    reviewed_by = reviewed_by.strip()

    if notes is not None:
        if not isinstance(notes, str):
            raise ValueError("Invalid review notes.")

        notes = notes.strip() or None

    if action in DOCUMENT_ACTIONS:
        if previous_status not in DOCUMENT_STATUSES:
            raise ValueError("Invalid previous document status.")

        if new_status != DOCUMENT_ACTIONS[action]:
            raise ValueError("Invalid document review transition.")

        if previous_status == new_status:
            raise ValueError("Document status has not changed.")

        if not isinstance(document_type, str) or not document_type.strip():
            raise ValueError("Document type is required.")

        if (
            not isinstance(document_sha256, str)
            or not re.fullmatch(r"[a-f0-9]{64}", document_sha256)
        ):
            raise ValueError("Valid document SHA-256 is required.")

    elif action in APPLICATION_TRANSITIONS:
        expected = APPLICATION_TRANSITIONS[action]

        reapproval = (
            action == "application_approved"
            and previous_status == "revoked"
            and new_status == "approved"
        )

        if (previous_status, new_status) != expected and not reapproval:
            raise ValueError("Invalid application review transition.")

        if document_type is not None or document_sha256 is not None:
            raise ValueError("Application events cannot identify documents.")

    else:
        raise ValueError("Unsupported administrative action.")

    if action in {
        "document_rejected",
        "additional_information_requested",
        "application_rejected",
        "approval_revoked",
    } and not notes:
        raise ValueError("A reason is required for this decision.")

    cursor = db.execute("""
        INSERT INTO verification_review_events (
            verification_id,
            document_type,
            document_sha256,
            action,
            previous_status,
            new_status,
            reviewed_by,
            notes
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        verification_id,
        document_type,
        document_sha256,
        action,
        previous_status,
        new_status,
        reviewed_by,
        notes,
    ))

    return cursor.lastrowid
