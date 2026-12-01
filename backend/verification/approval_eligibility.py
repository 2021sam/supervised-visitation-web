"""Validate professional verification approval prerequisites."""

from backend.registration.status import validate_publication

from backend.verification.identity import personal_name

from backend.verification.requirements import required_documents

from backend.verification.acquisition_matching import (
    matching_evidence,
    exact_court_match,
    normalize_email,
)


def validate_identity(db, application, profile):
    """Require the latest successful identity verification."""

    identity = db.execute("""
        SELECT *
        FROM verification_identity_checks
        WHERE verification_id = ?
        ORDER BY identity_check_id DESC
        LIMIT 1
    """, (
        application["verification_id"],
    )).fetchone()

    if identity is None or identity["status"] != "verified":
        raise ValueError(
            "Successful identity verification is required."
        )

    if identity["method"] != "manual_video":
        raise ValueError(
            "Identity verification method is not supported."
        )

    if (
        not application["submitted_at"]
        or application["submission_revision"] <= 0
        or identity["submission_revision"]
        != application["submission_revision"]
        or identity["checked_at"] < application["submitted_at"]
    ):
        raise ValueError(
            "Current identity verification is required."
        )

    registered_name = personal_name(
        profile["first_name"],
        profile["middle_name"],
        profile["last_name"],
    )

    verified_name = personal_name(
        identity["verified_first_name"],
        identity["verified_middle_name"],
        identity["verified_last_name"],
    )

    if not verified_name or registered_name != verified_name:
        raise ValueError(
            "Verified identity does not match the current profile."
        )

    return dict(identity)


def validate_court_directory(db, application, profile):
    """Require current administrative court directory evidence."""

    evidence = db.execute("""
        SELECT *
        FROM verification_court_evidence
        WHERE verification_id = ?
        ORDER BY evidence_id DESC
        LIMIT 1
    """, (
        application["verification_id"],
    )).fetchone()

    if evidence is None:
        raise ValueError(
            "Confirmed official court directory evidence is required."
        )

    if evidence["state_code"] != application["state_code"]:
        raise ValueError(
            "Court evidence state does not match the application."
        )

    if (
        not application["submitted_at"]
        or application["submission_revision"] <= 0
        or evidence["submission_revision"]
        != application["submission_revision"]
        or evidence["confirmed_at"] < application["submitted_at"]
    ):
        raise ValueError(
            "Current court directory confirmation is required."
        )

    matches = matching_evidence(
        {
            "name": evidence["listed_name"],
            "phone": evidence["listed_phone"],
            "email": evidence["listed_email"],
        },
        dict(profile),
    )

    if not matches:
        raise ValueError(
            "Court directory evidence does not match the current profile."
        )

    return dict(evidence)


def validate_accepted_credentials(db, application):
    """Require accepted documents for the applicable state."""

    requirements = required_documents(
        application["state_code"]
    )

    if requirements is None:
        raise ValueError(
            "Professional credential requirements are not configured "
            "for this state."
        )

    rows = db.execute("""
        SELECT document_type, status
        FROM verification_documents
        WHERE verification_id = ?
    """, (
        application["verification_id"],
    )).fetchall()

    accepted = {
        row["document_type"]
        for row in rows
        if row["status"] == "accepted"
    }

    missing = [
        document_type
        for document_type in requirements
        if document_type not in accepted
    ]

    if missing:
        raise ValueError(
            "Accepted credential documents are required: "
            + ", ".join(
                item.replace("_", " ")
                for item in missing
            )
        )

    return list(requirements)


def validate_approval_eligibility(
    db,
    application,
    verification_method,
    *,
    automatic=False,
):
    """Validate recorded evidence within the caller's transaction."""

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

    if verification_method not in (
        "court_directory",
        "credential_review",
    ):
        raise ValueError(
            "Unsupported professional verification method."
        )

    if required_documents(application["state_code"]) is None:
        raise ValueError(
            "Professional eligibility requirements are not configured "
            "for this state."
        )

    profile = db.execute("""
        SELECT *
        FROM registrations
        WHERE account_email = ?
          AND status != 'deleted'
    """, (
        application["account_email"],
    )).fetchone()

    if profile is None:
        raise ValueError(
            "Provider profile not found."
        )

    validate_publication(profile)

    if profile["state_code"] != application["state_code"]:
        raise ValueError(
            "Provider and application states do not match."
        )

    if automatic:
        if (
            verification_method != "court_directory"
            or application["status"] != "pending"
            or application["court_listed"] != "yes"
        ):
            raise ValueError("Automatic court authorization is not permitted.")

        identity = {"identity_check_id": None}
    else:
        identity = validate_identity(db, application, profile)

    result = {
        "verification_method": verification_method,
        "identity_check_id": identity["identity_check_id"],
        "verified_source_url": None,
        "court_evidence_id": None,
        "accepted_documents": [],
    }

    if verification_method == "court_directory":
        if application["court_listed"] not in ("yes", "unsure"):
            raise ValueError(
                "Application is not using court directory review."
            )

        evidence = validate_court_directory(
            db,
            application,
            profile,
        )

        if automatic:
            record = {
                "name": evidence["listed_name"],
                "phone": evidence["listed_phone"],
                "email": evidence["listed_email"],
                "county": evidence["county"],
                "state_code": evidence["state_code"],
            }

            if not (
                evidence["reviewed_by"] == "automatic"
                and evidence["extraction_method"] in ("docling", "html")
                and evidence["content_sha256"]
                and profile["email_verified_at"]
                and normalize_email(record["email"])
                and normalize_email(record["email"])
                    == normalize_email(profile["account_email"])
                and exact_court_match(record, dict(profile))
            ):
                raise ValueError("Exact official court directory match required.")

        result["verified_source_url"] = evidence["source_url"]
        result["court_evidence_id"] = evidence["evidence_id"]

    else:
        if application["court_listed"] != "no":
            raise ValueError(
                "Application is not using manual credential review."
            )

        result["accepted_documents"] = (
            validate_accepted_credentials(
                db,
                application,
            )
        )

    return result
