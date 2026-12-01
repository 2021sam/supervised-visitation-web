"""Retrieve private credential documents for administrative review."""

import hashlib
import hmac
import os
import stat

from contextlib import closing

from backend.registration.database import DATABASE_PATH, connect
from backend.verification.storage import (
    MAX_UPLOAD_BYTES,
    document_path,
)


def read_verified_document(document, storage_path=None):
    """Read stored bytes and verify their recorded integrity."""

    path = document_path(
        document["storage_key"],
        storage_path,
    )

    try:
        fd = os.open(
            path,
            os.O_RDONLY
            | os.O_NOFOLLOW
            | os.O_NONBLOCK,
        )

        with os.fdopen(fd, "rb") as source:
            metadata = os.fstat(source.fileno())

            if not stat.S_ISREG(metadata.st_mode):
                raise ValueError(
                    "Invalid credential storage file."
                )

            if metadata.st_size != document["size_bytes"]:
                raise ValueError(
                    "Credential document size mismatch."
                )

            if not 0 < metadata.st_size <= MAX_UPLOAD_BYTES:
                raise ValueError(
                    "Invalid credential document size."
                )

            data = source.read(MAX_UPLOAD_BYTES + 1)

    except OSError as exc:
        raise ValueError(
            "Credential document is unavailable."
        ) from exc

    if len(data) != document["size_bytes"]:
        raise ValueError(
            "Credential document size mismatch."
        )

    digest = hashlib.sha256(data).hexdigest()

    if not hmac.compare_digest(
        digest,
        document["sha256"],
    ):
        raise ValueError(
            "Credential document integrity check failed."
        )

    return data


def retrieve_document(
    verification_id,
    document_id,
    database_path=DATABASE_PATH,
    storage_path=None,
):
    """Return verified document bytes and administrative metadata."""

    with closing(connect(database_path)) as db:
        db.execute("BEGIN IMMEDIATE")

        document = db.execute("""
            SELECT
                document_id,
                verification_id,
                document_type,
                storage_key,
                content_type,
                size_bytes,
                sha256,
                status
            FROM verification_documents
            WHERE verification_id = ?
              AND document_id = ?
        """, (
            verification_id,
            document_id,
        )).fetchone()

        if document is None:
            raise ValueError("Credential document not found.")

        data = read_verified_document(
            document,
            storage_path,
        )

        return {
            "document_id": document["document_id"],
            "verification_id": document["verification_id"],
            "document_type": document["document_type"],
            "content_type": document["content_type"],
            "size_bytes": document["size_bytes"],
            "sha256": document["sha256"],
            "status": document["status"],
            "data": data,
        }
