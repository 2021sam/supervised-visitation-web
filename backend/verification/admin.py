"""Private administrative CLI for professional verification."""

import argparse
import json
import sys
import sqlite3

from pathlib import Path

from backend.registration.database import DATABASE_PATH
from backend.verification.application_approval import (
    approve_application,
)
from backend.verification.application_review import (
    review_application,
)
from backend.verification.qualifications import (
    QUALIFICATION_TYPES,
    QUALIFICATION_STATUSES,
    record_qualification_check,
)
from backend.verification.court_evidence import (
    record_court_evidence,
)
from backend.verification.identity import (
    IDENTITY_STATUSES,
    record_identity_check,
)
from backend.verification.document_review import (
    review_document,
)
from backend.verification.document_export import (
    export_document,
)
from backend.verification.acquisition_client import (
    extract_directory,
)
from backend.verification.review_candidates import (
    get_review_candidates,
)
from backend.verification.acquisition_matching import SOURCE
from backend.verification.review_queue import (
    list_applications,
    get_review_details,
)


def show_queue(args):
    return list_applications(
        status=args.status,
        database_path=args.database,
    )


def show_application(args):
    result = get_review_details(
        args.verification_id,
        database_path=args.database,
    )

    if result is None:
        raise ValueError("Application not found.")

    return result


def show_candidates(args):
    return get_review_candidates(
        args.verification_id,
        database_path=args.database,
        source_path=args.source,
    )


def extract_court_directory(args):
    return extract_directory(
        args.url,
        args.authorized_host,
    )


def export_credential_document(args):
    return export_document(
        args.verification_id,
        args.document_id,
        database_path=args.database,
    )


def review_credential_document(args):
    return review_document(
        verification_id=args.verification_id,
        document_id=args.document_id,
        expected_sha256=args.sha256,
        decision=args.decision,
        reviewed_by=args.reviewed_by,
        notes=args.notes,
        database_path=args.database,
        expected_submission_revision=args.revision,
    )


def record_provider_identity(args):
    return record_identity_check(
        verification_id=args.verification_id,
        expected_submission_revision=args.revision,
        status=args.status,
        reviewed_by=args.reviewed_by,
        review_notes=args.notes,
        verified_first_name=args.first_name,
        verified_middle_name=args.middle_name,
        verified_last_name=args.last_name,
        database_path=args.database,
    )


def record_provider_court_evidence(args):
    return record_court_evidence(
        verification_id=args.verification_id,
        expected_submission_revision=args.revision,
        court_name=args.court_name,
        state_code=args.state,
        county=args.county,
        source_url=args.source_url,
        authorized_host=args.authorized_host,
        content_sha256=args.sha256,
        listed_name=args.listed_name,
        listed_phone=args.listed_phone,
        listed_email=args.listed_email,
        extraction_method=args.extraction_method,
        reviewed_by=args.reviewed_by,
        review_notes=args.notes,
        database_path=args.database,
    )


def record_provider_qualification(args):
    return record_qualification_check(
        verification_id=args.verification_id,
        expected_submission_revision=args.revision,
        qualification_type=args.type,
        status=args.status,
        reviewed_by=args.reviewed_by,
        review_notes=args.notes,
        evidence_reference=args.evidence_reference,
        valid_until=args.valid_until,
        database_path=args.database,
    )


def record_application_decision(args):
    return review_application(
        verification_id=args.verification_id,
        decision=args.decision,
        reviewed_by=args.reviewed_by,
        notes=args.notes,
        database_path=args.database,
        expected_submission_revision=args.revision,
    )


def add_application_decision_command(
    commands,
    name,
    decision,
    description,
):
    command = commands.add_parser(
        name,
        help=description,
    )

    command.add_argument(
        "verification_id",
        type=int,
        help="Verification application ID.",
    )

    command.add_argument(
        "--revision",
        required=True,
        type=int,
        help="Expected application submission revision.",
    )

    command.add_argument(
        "--reviewed-by",
        required=True,
        help="Administrator identification.",
    )

    command.add_argument(
        "--notes",
        required=True,
        help="Required explanation for the decision.",
    )

    command.set_defaults(
        handler=record_application_decision,
        decision=decision,
    )


def approve_provider_application(args):
    return approve_application(
        verification_id=args.verification_id,
        expected_submission_revision=args.revision,
        verification_method=args.method,
        reviewed_by=args.reviewed_by,
        notes=args.notes,
        database_path=args.database,
    )


def build_parser():
    parser = argparse.ArgumentParser(
        description="Private SVD verification administration."
    )

    parser.add_argument(
        "--database",
        type=Path,
        default=DATABASE_PATH,
        help="Registration database path.",
    )

    commands = parser.add_subparsers(
        dest="command",
        required=True,
    )

    queue = commands.add_parser(
        "queue",
        help="List verification applications.",
    )

    queue.add_argument(
        "--status",
        default="pending",
        choices=(
            "draft",
            "pending",
            "approved",
            "additional_information_required",
            "rejected",
            "revoked",
        ),
    )

    queue.set_defaults(handler=show_queue)

    show = commands.add_parser(
        "show",
        help="Inspect a verification application.",
    )

    show.add_argument(
        "verification_id",
        type=int,
    )

    show.set_defaults(handler=show_application)

    candidates = commands.add_parser(
        "candidates",
        help="Find private acquisition candidates.",
    )

    candidates.add_argument(
        "verification_id",
        type=int,
    )

    candidates.add_argument(
        "--source",
        type=Path,
        default=SOURCE,
        help="Private acquisition database path.",
    )

    candidates.set_defaults(handler=show_candidates)

    extract = commands.add_parser(
        "extract",
        help="Extract an authorized official court directory.",
    )

    extract.add_argument(
        "url",
        help="Official court directory URL.",
    )

    extract.add_argument(
        "--authorized-host",
        required=True,
        help="Independently confirmed official court hostname.",
    )

    extract.set_defaults(handler=extract_court_directory)

    document = commands.add_parser(
        "document",
        help="Export a private credential for administrative review.",
    )

    document.add_argument(
        "verification_id",
        type=int,
        help="Verification application ID.",
    )

    document.add_argument(
        "document_id",
        type=int,
        help="Credential document ID.",
    )

    document.set_defaults(
        handler=export_credential_document,
    )

    review = commands.add_parser(
        "review-document",
        help="Accept or reject a reviewed credential.",
    )

    review.add_argument(
        "verification_id",
        type=int,
        help="Verification application ID.",
    )

    review.add_argument(
        "document_id",
        type=int,
        help="Credential document ID.",
    )

    review.add_argument(
        "--revision",
        required=True,
        type=int,
        help="Expected application submission revision.",
    )

    review.add_argument(
        "--sha256",
        required=True,
        help="SHA-256 fingerprint of the reviewed credential.",
    )

    review.add_argument(
        "--decision",
        required=True,
        choices=("accepted", "rejected"),
    )

    review.add_argument(
        "--reviewed-by",
        required=True,
        help="Administrator identification.",
    )

    review.add_argument(
        "--notes",
        help="Review notes; required for rejection.",
    )

    review.set_defaults(
        handler=review_credential_document,
    )

    identity = commands.add_parser(
        "identity",
        help="Record a manual provider identity verification.",
    )

    identity.add_argument(
        "verification_id",
        type=int,
        help="Verification application ID.",
    )

    identity.add_argument(
        "--revision",
        required=True,
        type=int,
        help="Expected application submission revision.",
    )

    identity.add_argument(
        "--status",
        required=True,
        choices=sorted(IDENTITY_STATUSES),
    )

    identity.add_argument(
        "--first-name",
        help="Verified first name; required when verified.",
    )

    identity.add_argument(
        "--middle-name",
        help="Verified middle name, when applicable.",
    )

    identity.add_argument(
        "--last-name",
        help="Verified last name; required when verified.",
    )

    identity.add_argument(
        "--reviewed-by",
        required=True,
        help="Administrator identification.",
    )

    identity.add_argument(
        "--notes",
        required=True,
        help="Review explanation. Do not include sensitive ID details.",
    )

    identity.set_defaults(
        handler=record_provider_identity,
    )

    court = commands.add_parser(
        "court-evidence",
        help="Record independently reviewed official court evidence.",
    )

    court.add_argument(
        "verification_id",
        type=int,
        help="Verification application ID.",
    )

    court.add_argument(
        "--revision",
        required=True,
        type=int,
        help="Expected application submission revision.",
    )

    court.add_argument(
        "--court-name",
        required=True,
    )

    court.add_argument(
        "--state",
        required=True,
        help="Two-letter court jurisdiction state code.",
    )

    court.add_argument(
        "--county",
        help="Court county, when applicable.",
    )

    court.add_argument(
        "--source-url",
        required=True,
        help="Official court directory HTTPS URL.",
    )

    court.add_argument(
        "--authorized-host",
        required=True,
        help="Independently confirmed official court hostname.",
    )

    court.add_argument(
        "--listed-name",
        required=True,
        help="Provider name as published by the court.",
    )

    court.add_argument(
        "--listed-phone",
        help="Provider phone as published by the court.",
    )

    court.add_argument(
        "--listed-email",
        help="Provider email as published by the court.",
    )

    court.add_argument(
        "--extraction-method",
        required=True,
        choices=("docling", "html", "manual"),
        help="Evidence method; all PDF extraction must use Docling.",
    )

    court.add_argument(
        "--sha256",
        help="Source fingerprint; required for Docling or HTML extraction.",
    )

    court.add_argument(
        "--reviewed-by",
        required=True,
        help="Administrator identification.",
    )

    court.add_argument(
        "--notes",
        required=True,
        help="Independent court evidence review explanation.",
    )

    court.set_defaults(
        handler=record_provider_court_evidence,
    )

    qualification = commands.add_parser(
        "qualification",
        help="Record an independently reviewed professional qualification.",
    )

    qualification.add_argument(
        "verification_id",
        type=int,
        help="Verification application ID.",
    )

    qualification.add_argument(
        "--revision",
        required=True,
        type=int,
        help="Expected application submission revision.",
    )

    qualification.add_argument(
        "--type",
        required=True,
        choices=sorted(QUALIFICATION_TYPES),
        help="Professional qualification being reviewed.",
    )

    qualification.add_argument(
        "--status",
        required=True,
        choices=sorted(QUALIFICATION_STATUSES),
    )

    qualification.add_argument(
        "--evidence-reference",
        help="Supporting evidence; required for confirmed or not applicable.",
    )

    qualification.add_argument(
        "--valid-until",
        help="Optional expiration date YYYY-MM-DD for confirmed qualifications.",
    )

    qualification.add_argument(
        "--reviewed-by",
        required=True,
        help="Administrator identification.",
    )

    qualification.add_argument(
        "--notes",
        required=True,
        help="Review explanation. Do not include sensitive personal information.",
    )

    qualification.set_defaults(
        handler=record_provider_qualification,
    )

    add_application_decision_command(
        commands,
        name="request-information",
        decision="additional_information_required",
        description="Request additional provider information.",
    )

    add_application_decision_command(
        commands,
        name="reject",
        decision="rejected",
        description="Reject a pending verification application.",
    )

    approve = commands.add_parser(
        "approve",
        help="Approve a fully verified professional provider.",
    )

    approve.add_argument(
        "verification_id",
        type=int,
        help="Verification application ID.",
    )

    approve.add_argument(
        "--revision",
        required=True,
        type=int,
        help="Expected application submission revision.",
    )

    approve.add_argument(
        "--method",
        required=True,
        choices=("court_directory", "credential_review"),
        help="Professional verification method.",
    )

    approve.add_argument(
        "--reviewed-by",
        required=True,
        help="Administrator identification.",
    )

    approve.add_argument(
        "--notes",
        help="Optional approval notes. Do not include sensitive personal information.",
    )

    approve.set_defaults(
        handler=approve_provider_application,
    )

    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        if (
            args.command != "extract"
            and not args.database.is_file()
        ):
            raise ValueError(
                "Registration database does not exist."
            )

        result = args.handler(args)

        print(json.dumps(
            result,
            indent=2,
            ensure_ascii=False,
        ))

        return 0

    except (ValueError, OSError, sqlite3.Error) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
