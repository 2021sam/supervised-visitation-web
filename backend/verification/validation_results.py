"""Persist court directory validation results and history."""

import json

from contextlib import closing
from datetime import datetime, timezone

from backend.registration.database import DATABASE_PATH, connect


def save_validation_result(
    verification_id,
    revision,
    url,
    status,
    reasons,
    database_path=DATABASE_PATH,
):
    if status not in (
        "processing",
        "validated",
        "rejected",
        "unable_to_verify",
    ):
        raise ValueError("Invalid validation status.")

    result = {
        "status": status,
        "reasons": reasons,
        "url": url,
        "submission_revision": revision,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }

    with closing(connect(database_path)) as db, db:
        db.execute("BEGIN IMMEDIATE")

        row = db.execute("""
            SELECT court_validation_result
            FROM provider_verifications
            WHERE verification_id = ?
              AND submission_revision = ?
              AND court_directory_url = ?
        """, (verification_id, revision, url)).fetchone()

        if row is None:
            return False

        previous = json.loads(
            row["court_validation_result"] or "{}"
        )

        history = previous.get("history", [])

        if previous.get("status"):
            history.append({
                key: value
                for key, value in previous.items()
                if key != "history"
            })

        result["history"] = history

        db.execute("""
            UPDATE provider_verifications
            SET court_validation_result = ?
            WHERE verification_id = ?
        """, (json.dumps(result), verification_id))

    return True
