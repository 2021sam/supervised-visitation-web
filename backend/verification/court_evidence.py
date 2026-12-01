"""Record private administrative court directory evidence."""

import re

from contextlib import closing

from backend.verification.review_revision import (
    validate_review_revision,
)
from urllib.parse import urlsplit

from backend.registration.database import (
    DATABASE_PATH,
    connect,
)

from backend.verification.acquisition_matching import (
    matching_evidence,
    exact_court_match,
)


def required_text(value, label):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} is required.")

    return value.strip()


def validate_source(source_url, authorized_host):
    source_url = required_text(source_url, "Source URL")
    authorized_host = required_text(
        authorized_host,
        "Authorized hostname",
    ).lower()

    if any(character.isspace() for character in source_url):
        raise ValueError("Invalid source URL.")

    parsed = urlsplit(source_url)

    if (
        parsed.scheme != "https"
        or parsed.hostname != authorized_host
        or parsed.username is not None
        or parsed.password is not None
        or parsed.port not in (None, 443)
        or parsed.fragment
    ):
        raise ValueError(
            "Source must use the authorized HTTPS hostname."
        )

    return source_url


def record_court_evidence(
    verification_id,
    *,
    expected_submission_revision,
    court_name,
    state_code,
    county=None,
    source_url,
    authorized_host,
    content_sha256=None,
    listed_name,
    listed_phone=None,
    listed_email=None,
    extraction_method,
    reviewed_by,
    review_notes,
    database_path=DATABASE_PATH,
    automatic=False,
    expected_directory_url=None,
):
    """Record a reviewed court listing without approving an application."""

    court_name = required_text(court_name, "Court name")
    state_code = required_text(state_code, "State").upper()
    listed_name = required_text(listed_name, "Listed name")
    reviewed_by = required_text(reviewed_by, "Reviewer")
    review_notes = required_text(review_notes, "Review notes")

    source_url = validate_source(
        source_url,
        authorized_host,
    )

    if not re.fullmatch(r"[A-Z]{2}", state_code):
        raise ValueError("Invalid state code.")

    if extraction_method not in ("docling", "html", "manual"):
        raise ValueError("Invalid extraction method.")

    if content_sha256 is not None:
        if (
            not isinstance(content_sha256, str)
            or not re.fullmatch(
                r"[a-f0-9]{64}",
                content_sha256,
            )
        ):
            raise ValueError("Invalid document fingerprint.")

    elif extraction_method != "manual":
        raise ValueError("Document fingerprint is required.")

    listed_phone = (listed_phone or "").strip() or None
    listed_email = (listed_email or "").strip() or None

    if not listed_phone and not listed_email:
        raise ValueError(
            "Listed phone or email is required."
        )

    with closing(connect(database_path)) as db:
        with db:
            db.execute("BEGIN IMMEDIATE")

            application = db.execute("""
                SELECT *
                FROM provider_verifications
                WHERE verification_id = ?
            """, (verification_id,)).fetchone()

            if application is None:
                raise ValueError(
                    "Verification application not found."
                )

            validate_review_revision(
                db,
                application,
                expected_submission_revision,
            )

            if application["status"] != "pending":
                raise ValueError(
                    "Application must be pending review."
                )

            if application["court_listed"] not in (
                "yes",
                "unsure",
            ):
                raise ValueError(
                    "Application is not using court directory review."
                )

            if application["state_code"] != state_code:
                raise ValueError(
                    "Court jurisdiction does not match application."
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

            if profile["state_code"] != state_code:
                raise ValueError(
                    "Court jurisdiction does not match provider profile."
                )

            if automatic:
                if application["court_directory_url"] != expected_directory_url:
                    raise ValueError("Court directory URL has changed.")

                if not exact_court_match(
                    {
                        "name": listed_name,
                        "phone": listed_phone,
                        "email": listed_email,
                        "county": county,
                        "state_code": state_code,
                    },
                    dict(profile),
                ):
                    raise ValueError("Exact court listing match is required.")

            evidence = matching_evidence(
                {
                    "name": listed_name,
                    "phone": listed_phone,
                    "email": listed_email,
                },
                dict(profile),
            )

            if not evidence:
                raise ValueError(
                    "Court listing does not match provider identity."
                )

            cursor = db.execute("""
                INSERT INTO verification_court_evidence (
                    verification_id,
                    submission_revision,
                    court_name,
                    state_code,
                    county,
                    source_url,
                    content_sha256,
                    listed_name,
                    listed_phone,
                    listed_email,
                    extraction_method,
                    reviewed_by,
                    review_notes
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                verification_id,
                application["submission_revision"],
                court_name,
                state_code,
                county,
                source_url,
                content_sha256,
                listed_name,
                listed_phone,
                listed_email,
                extraction_method,
                reviewed_by,
                review_notes,
            ))

            result = db.execute("""
                SELECT *
                FROM verification_court_evidence
                WHERE evidence_id = ?
            """, (cursor.lastrowid,)).fetchone()

            return {
                **dict(result),
                "matching_evidence": evidence,
            }


def list_court_evidence(
    verification_id,
    database_path=DATABASE_PATH,
):
    """Return private historical court confirmations."""

    with closing(connect(database_path)) as db:
        rows = db.execute("""
            SELECT *
            FROM verification_court_evidence
            WHERE verification_id = ?
            ORDER BY evidence_id
        """, (verification_id,)).fetchall()

        return [dict(row) for row in rows]
