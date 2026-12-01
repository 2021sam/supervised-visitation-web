"""Automatically confirm exact official court directory matches."""

import logging

from contextlib import closing

from backend.verification.validation_results import save_validation_result
from urllib.parse import urlsplit

from backend.registration.database import DATABASE_PATH, connect
from backend.verification.automatic_extraction import (
    extract_submitted_directory,
    find_exact_extracted_match,
    explain_extracted_mismatch,
)
from backend.verification.registry_evidence import registry_document_evidence
from backend.verification.acquisition_matching import (
    find_acquisition_candidates,
    exact_court_match,
)
from backend.verification.submission import submit_application
from backend.verification.court_evidence import record_court_evidence
from backend.verification.application_approval import approve_application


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

    def persist(status, reasons, revision=None):
        return save_validation_result(
            profile["verification_id"],
            profile["submission_revision"] if revision is None else revision,
            expected_url,
            status,
            reasons,
            database_path,
        )

    if not persist("processing", [
        "Checking official court directory."
    ]):
        return None

    try:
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
            persist("processing", [
                "Retrieving and extracting official court directory."
            ])

            result = extract_submitted_directory(expected_url, profile)

            if result.get("directory_validated") is True:
                persist("processing", [
                    "Directory extracted successfully.",
                    "Comparing supervisor name, phone, email, county and state."
                ])

            candidate = find_exact_extracted_match(result, profile)

        if not candidate:
            if result.get("status") == "manual_review":
                persist("unable_to_verify", [
                    result.get("reason", "Court source could not be authorized.")
                ])
            elif result.get("directory_validated") is not True:
                persist("rejected", [
                    result.get("validation_reason") or
                    "Document could not be validated as a supervisor directory."
                ])
            else:
                persist(
                    "rejected",
                    explain_extracted_mismatch(result, profile),
                )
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

        evidence = record_court_evidence(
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

        persist("validated", [
            "Name, phone, email, county and state match."
        ], current["submission_revision"])

        approve_application(
            current["verification_id"],
            expected_submission_revision=current["submission_revision"],
            verification_method="court_directory",
            reviewed_by="automatic",
            notes="Authorized based on exact official court directory match.",
            database_path=database_path,
            automatic=True,
        )

        return evidence

    except Exception as exc:
        logging.exception("Automatic court validation failed.")
        persist("unable_to_verify", [
            str(exc) if isinstance(exc, RuntimeError)
            else "Court directory extraction or confirmation failed."
        ])
        return None
