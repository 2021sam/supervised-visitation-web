"""Read-only administrative verification queries."""

from contextlib import closing

from backend.registration.agreements import agreement_history

from backend.registration.database import DATABASE_PATH, connect


APPLICATION_STATUSES = {
    "draft",
    "pending",
    "approved",
    "additional_information_required",
    "rejected",
    "revoked",
}


def list_applications(
    status="pending",
    database_path=DATABASE_PATH,
):
    """Return applications in the selected review queue."""

    if status != "all" and status not in APPLICATION_STATUSES:
        raise ValueError("Invalid verification status.")

    with closing(connect(database_path)) as db:
        rows = db.execute("""
            SELECT
                v.verification_id,
                v.account_email,
                v.court_listed,
                v.state_code,
                v.status,
                v.submitted_at,
                v.updated_at,
                r.first_name,
                r.last_name,
                r.provider_type,
                r.business_name,
                r.county,
                (
                    SELECT COUNT(*)
                    FROM verification_documents d
                    WHERE d.verification_id = v.verification_id
                ) AS document_count,
                (
                    SELECT COUNT(*)
                    FROM verification_documents d
                    WHERE d.verification_id = v.verification_id
                      AND d.status = 'accepted'
                ) AS accepted_document_count
            FROM provider_verifications v
            LEFT JOIN registrations r
              ON r.account_email = v.account_email
            WHERE (? = 'all' OR v.status = ?)
              AND (
                  r.status IS NULL
                  OR r.status != 'deleted'
              )
            ORDER BY
                COALESCE(v.submitted_at, v.created_at),
                v.verification_id
        """, (status, status)).fetchall()

        return [dict(row) for row in rows]


def get_review_details(
    verification_id,
    database_path=DATABASE_PATH,
):
    """Return private application details for administrative review."""

    with closing(connect(database_path)) as db:
        db.execute("BEGIN")

        application = db.execute("""
            SELECT *
            FROM provider_verifications
            WHERE verification_id = ?
        """, (verification_id,)).fetchone()

        if application is None:
            return None

        profile = db.execute("""
            SELECT
                registration_id,
                account_email,
                first_name,
                middle_name,
                last_name,
                provider_type,
                business_name,
                professional_title,
                phone,
                email,
                website,
                city,
                state_code,
                county,
                service_counties,
                zip_code,
                email_verified_at,
                phone_verified_at,
                status
            FROM registrations
            WHERE account_email = ?
        """, (application["account_email"],)).fetchone()

        documents = db.execute("""
            SELECT
                document_id,
                document_type,
                content_type,
                size_bytes,
                sha256,
                status,
                reviewed_by,
                review_notes,
                reviewed_at,
                uploaded_at
            FROM verification_documents
            WHERE verification_id = ?
            ORDER BY document_type
        """, (verification_id,)).fetchall()

        court_evidence = db.execute("""
            SELECT *
            FROM verification_court_evidence
            WHERE verification_id = ?
            ORDER BY evidence_id
        """, (verification_id,)).fetchall()

        identity_checks = db.execute("""
            SELECT *
            FROM verification_identity_checks
            WHERE verification_id = ?
            ORDER BY identity_check_id
        """, (verification_id,)).fetchall()

        qualification_checks = db.execute("""
            SELECT *
            FROM verification_qualification_checks
            WHERE verification_id = ?
            ORDER BY qualification_check_id
        """, (verification_id,)).fetchall()

        events = db.execute("""
            SELECT *
            FROM verification_review_events
            WHERE verification_id = ?
            ORDER BY event_id
        """, (verification_id,)).fetchall()

        return {
            "application": dict(application),
            "profile": dict(profile) if profile else None,
            "agreements": (
                agreement_history(db, profile["registration_id"])
                if profile else []
            ),
            "documents": [dict(row) for row in documents],
            "court_evidence": [
                dict(row) for row in court_evidence
            ],
            "identity_checks": [
                dict(row) for row in identity_checks
            ],
            "latest_identity_check": (
                dict(identity_checks[-1])
                if identity_checks else None
            ),
            "qualification_checks": [
                dict(row) for row in qualification_checks
            ],
            "latest_qualification_checks": {
                row["qualification_type"]: dict(row)
                for row in qualification_checks
            },
            "review_events": [dict(row) for row in events],
        }
