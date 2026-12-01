"""Validate accepted professional credential evidence."""

import hmac

from backend.verification.requirements import required_documents
from backend.verification.document_retrieval import (
    read_verified_document,
)


def validate_credential_eligibility(
    db,
    application,
    storage_path=None,
):
    """Validate credential evidence within the caller's transaction."""

    if not db.in_transaction:
        raise ValueError(
            "An active database transaction is required."
        )

    if application["status"] not in ("pending", "revoked"):
        raise ValueError(
            "Application must be pending review."
        )

    if application["submission_revision"] <= 0:
        raise ValueError(
            "A valid application submission revision is required."
        )

    if application["court_listed"] != "no":
        raise ValueError(
            "Application is not using manual credential review."
        )

    requirements = required_documents(
        application["state_code"]
    )

    if requirements is None:
        raise ValueError(
            "Professional credential requirements are not configured "
            "for this state."
        )

    verification_id = application["verification_id"]

    documents = db.execute("""
        SELECT *
        FROM verification_documents
        WHERE verification_id = ?
    """, (verification_id,)).fetchall()

    by_type = {
        row["document_type"]: row
        for row in documents
    }

    accepted = []

    for kind in requirements:
        label = kind.replace("_", " ")
        document = by_type.get(kind)

        if document is None or document["status"] != "accepted":
            raise ValueError(
                f"Accepted credential required: {label}."
            )

        event = db.execute("""
            SELECT *
            FROM verification_review_events
            WHERE verification_id = ?
              AND document_type = ?
              AND action IN (
                  'document_accepted',
                  'document_rejected'
              )
            ORDER BY event_id DESC
            LIMIT 1
        """, (
            verification_id,
            kind,
        )).fetchone()

        if (
            event is None
            or event["action"] != "document_accepted"
            or event["new_status"] != "accepted"
        ):
            raise ValueError(
                f"Credential acceptance audit required: {label}."
            )

        if not hmac.compare_digest(
            document["sha256"],
            event["document_sha256"],
        ):
            raise ValueError(
                f"Credential acceptance fingerprint mismatch: {label}."
            )

        if (
            not document["reviewed_by"]
            or not document["reviewed_at"]
            or document["reviewed_by"] != event["reviewed_by"]
            or document["reviewed_at"] != event["created_at"]
            or document["reviewed_at"] < document["uploaded_at"]
        ):
            raise ValueError(
                f"Credential acceptance metadata mismatch: {label}."
            )

        read_verified_document(
            document,
            storage_path,
        )

        accepted.append({
            "document_id": document["document_id"],
            "document_type": kind,
            "sha256": document["sha256"],
            "acceptance_event_id": event["event_id"],
            "reviewed_by": document["reviewed_by"],
            "reviewed_at": document["reviewed_at"],
        })

    return accepted
