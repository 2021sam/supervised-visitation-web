"""Private storage for professional credential documents."""

import hashlib
import os
import re

from pathlib import Path
from uuid import uuid4


MAX_UPLOAD_BYTES = 10 * 1024 * 1024

DEFAULT_STORAGE_PATH = (
    Path.home()
    / "private"
    / "supervised-visitation-web"
    / "credentials"
)

KEY_PATTERN = re.compile(r"[a-f0-9]{32}")


def storage_root(storage_path=None):
    if storage_path is None:
        storage_path = os.environ.get(
            "VERIFICATION_STORAGE_PATH",
            str(DEFAULT_STORAGE_PATH),
        )

    root = Path(storage_path).expanduser()

    root.mkdir(
        mode=0o700,
        parents=True,
        exist_ok=True,
    )

    if root.is_symlink() or not root.is_dir():
        raise ValueError("Invalid credential storage directory.")

    root.chmod(0o700)

    return root


def document_path(storage_key, storage_path=None):
    if not isinstance(storage_key, str):
        raise ValueError("Invalid document storage key.")

    if not KEY_PATTERN.fullmatch(storage_key):
        raise ValueError("Invalid document storage key.")

    return storage_root(storage_path) / storage_key


def store_document(data, storage_path=None):
    if not isinstance(data, bytes):
        raise ValueError("Invalid document data.")

    if not data or len(data) > MAX_UPLOAD_BYTES:
        raise ValueError("Document must be between 1 byte and 10 MB.")

    storage_key = uuid4().hex
    path = document_path(storage_key, storage_path)

    fd = os.open(
        path,
        os.O_WRONLY
        | os.O_CREAT
        | os.O_EXCL
        | os.O_NOFOLLOW,
        0o600,
    )

    try:
        with os.fdopen(fd, "wb") as output:
            output.write(data)
            output.flush()
            os.fsync(output.fileno())
    except Exception:
        path.unlink(missing_ok=True)
        raise

    return {
        "storage_key": storage_key,
        "size_bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
    }


def remove_document(storage_key, storage_path=None):
    path = document_path(storage_key, storage_path)
    path.unlink(missing_ok=True)
