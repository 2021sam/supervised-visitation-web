"""Export verified credentials for private administrative review."""

import os
import stat

from pathlib import Path
from uuid import uuid4

from backend.registration.database import DATABASE_PATH
from backend.verification.document_retrieval import (
    retrieve_document,
)


DEFAULT_EXPORT_PATH = (
    Path.home()
    / "private"
    / "supervised-visitation-web"
    / "review-exports"
)

EXTENSIONS = {
    "application/pdf": ".pdf",
    "image/jpeg": ".jpg",
    "image/png": ".png",
}


def export_document(
    verification_id,
    document_id,
    *,
    database_path=DATABASE_PATH,
    storage_path=None,
    export_path=None,
):
    """Export verified bytes and return metadata without raw data."""

    document = retrieve_document(
        verification_id,
        document_id,
        database_path=database_path,
        storage_path=storage_path,
    )

    extension = EXTENSIONS.get(document["content_type"])

    if extension is None:
        raise ValueError("Unsupported credential content type.")

    root = Path(
        export_path
        if export_path is not None
        else DEFAULT_EXPORT_PATH
    ).expanduser()

    root.mkdir(
        mode=0o700,
        parents=True,
        exist_ok=True,
    )

    directory_fd = os.open(
        root,
        os.O_RDONLY
        | os.O_DIRECTORY
        | os.O_NOFOLLOW,
    )

    try:
        metadata = os.fstat(directory_fd)

        if metadata.st_uid != os.getuid():
            raise ValueError(
                "Credential export directory has an invalid owner."
            )

        if stat.S_IMODE(metadata.st_mode) != 0o700:
            raise ValueError(
                "Credential export directory must have 0700 permissions."
            )

        filename = (
            f"credential-{verification_id}-"
            f"{document_id}-{uuid4().hex}{extension}"
        )

        fd = os.open(
            filename,
            os.O_WRONLY
            | os.O_CREAT
            | os.O_EXCL
            | os.O_NOFOLLOW,
            0o600,
            dir_fd=directory_fd,
        )

        try:
            with os.fdopen(fd, "wb") as output:
                os.fchmod(output.fileno(), 0o600)
                output.write(document["data"])
                output.flush()
                os.fsync(output.fileno())

        except Exception:
            os.unlink(
                filename,
                dir_fd=directory_fd,
            )
            raise

    finally:
        os.close(directory_fd)

    return {
        **{
            key: value
            for key, value in document.items()
            if key != "data"
        },
        "export_path": str(root.absolute() / filename),
    }
