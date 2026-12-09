"""Prevent concurrent delivery of the same inquiry."""

import fcntl
import os

from contextlib import contextmanager
from pathlib import Path


@contextmanager
def delivery_lock(database_path, submission_id):
    database_path = Path(database_path)
    directory = database_path.parent / f"{database_path.stem}_locks"
    directory.mkdir(mode=0o700, exist_ok=True)

    path = directory / f"{int(submission_id)}.lock"

    fd = os.open(path, os.O_CREAT | os.O_RDWR, 0o600)

    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)
