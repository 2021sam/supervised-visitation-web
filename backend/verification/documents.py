"""Account-scoped professional credential document persistence."""

from contextlib import closing

from backend.registration.database import DATABASE_PATH, connect
from backend.verification.file_validation import validate_document
from backend.verification.requirements import required_documents
from backend.verification.storage import (
    store_document,
    remove_document,
)


EDITABLE_STATUSES = {
    "draft",
    "additional_information_required",
}


def find_application(db, email):
    return db.execute("""
        SELECT verification_id, court_listed, state_code, status
        FROM provider_verifications
        WHERE account_email = ?
    """, (email.strip().lower(),)).fetchone()


def list_documents(email, database_path=DATABASE_PATH):
    with closing(connect(database_path)) as db:
        rows = db.execute("""
            SELECT
                d.document_type,
                d.content_type,
                d.size_bytes,
                d.status,
                d.uploaded_at
            FROM verification_documents d
            JOIN provider_verifications v
              ON v.verification_id = d.verification_id
            WHERE v.account_email = ?
            ORDER BY d.document_type
        """, (email.strip().lower(),)).fetchall()

        return [dict(row) for row in rows]


def save_document(
    email,
    document_type,
    data,
    database_path=DATABASE_PATH,
    storage_path=None,
):
    content_type = validate_document(data)

    stored = None
    previous_key = None

    try:
        with closing(connect(database_path)) as db, db:
            db.execute("BEGIN IMMEDIATE")

            application = find_application(db, email)

            if not application:
                raise ValueError(
                    "Save your verification selection first."
                )

            if application["status"] not in EDITABLE_STATUSES:
                raise ValueError(
                    "Your verification application is not editable."
                )

            if application["court_listed"] != "no":
                raise ValueError(
                    "Credential uploads are not required for this pathway."
                )

            requirements = required_documents(
                application["state_code"]
            )

            if requirements is None:
                raise ValueError(
                    "Contact us for your state's credential requirements."
                )

            if document_type not in requirements:
                raise ValueError("Invalid credential document type.")

            verification_id = application["verification_id"]

            previous = db.execute("""
                SELECT storage_key
                FROM verification_documents
                WHERE verification_id = ?
                  AND document_type = ?
            """, (verification_id, document_type)).fetchone()

            if previous:
                previous_key = previous["storage_key"]

            stored = store_document(data, storage_path)

            db.execute("""
                INSERT INTO verification_documents (
                    verification_id,
                    document_type,
                    storage_key,
                    content_type,
                    size_bytes,
                    sha256
                )
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT (
                    verification_id,
                    document_type
                )
                DO UPDATE SET
                    storage_key = excluded.storage_key,
                    content_type = excluded.content_type,
                    size_bytes = excluded.size_bytes,
                    sha256 = excluded.sha256,
                    status = 'pending',
                    reviewed_by = NULL,
                    review_notes = NULL,
                    reviewed_at = NULL,
                    uploaded_at = CURRENT_TIMESTAMP
            """, (
                verification_id,
                document_type,
                stored["storage_key"],
                content_type,
                stored["size_bytes"],
                stored["sha256"],
            ))

    except Exception:
        if stored:
            remove_document(
                stored["storage_key"],
                storage_path,
            )
        raise

    if previous_key:
        remove_document(previous_key, storage_path)

    return list_documents(email, database_path)
