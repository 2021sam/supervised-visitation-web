"""Automatically confirm exact official court directory matches."""

from contextlib import closing
from urllib.parse import urlsplit

from backend.registration.database import DATABASE_PATH, connect
from backend.verification.automatic_extraction import (
    extract_submitted_directory,
    find_exact_extracted_match,
)
from backend.verification.registry_evidence import registry_document_evidence
from backend.verification.acquisition_matching import (
    find_acquisition_candidates,
    exact_court_match,
)
from backend.verification.submission import submit_application
from backend.verification.court_evidence import record_court_evidence


def confirm_saved_directory(email, expected_url, database_path=DATABASE_PATH):
    def read_current():
        with closing(connect(database_path)) as db:
            row = db.execute("""
                SELECT r.*, v.verification_id,
                       v.submission_revision,
                       v.status AS verification_status,
                       v.court_directory_url,
                       v.court_listed
                FROM registrations r
                JOIN provider_verifications v
                  ON v.account_email = r.account_email
                WHERE r.account_email = ?
                  AND r.status != 'deleted'
            """, (email.strip().lower(),)).fetchone()

        return dict(row) if row else None

    profile = read_current()

    if (
        not profile
        or profile["court_listed"] != "yes"
        or profile["court_directory_url"] != expected_url
    ):
        return None

    matches = [
        record
        for record in find_acquisition_candidates(profile)
        if record["source_url"] == expected_url
        and exact_court_match(record, profile)
    ]

    result = None
    candidate = None

    if len(matches) == 1:
        result = registry_document_evidence(matches[0])
        if result:
            candidate = matches[0]

    if result is None:
        result = extract_submitted_directory(expected_url, profile)
        candidate = find_exact_extracted_match(result, profile)

    if not candidate:
        return None

    current = read_current()

    if current != profile:
        return None

    if current["verification_status"] in (
        "draft", "additional_information_required"
    ):
        submit_application(email, database_path)
        current = read_current()

    if (
        not current
        or current["verification_status"] != "pending"
        or current["court_directory_url"] != expected_url
    ):
        return None

    return record_court_evidence(
        current["verification_id"],
        expected_submission_revision=current["submission_revision"],
        court_name=f'{candidate["county"]} Superior Court',
        state_code=candidate["state_code"],
        county=candidate["county"],
        source_url=result["source_url"],
        authorized_host=urlsplit(expected_url).hostname,
        content_sha256=result["content_sha256"],
        listed_name=candidate["name"],
        listed_phone=candidate["phone"],
        listed_email=candidate["email"],
        extraction_method=result["extraction_method"],
        reviewed_by="automatic",
        review_notes="Exact official court directory match.",
        database_path=database_path,
        automatic=True,
        expected_directory_url=expected_url,
    )
