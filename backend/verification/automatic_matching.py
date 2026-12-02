from backend.verification.acquisition_matching import normalize_county

"""Automatically search official court records."""

from contextlib import closing

from backend.verification.automatic_extraction import (
    explain_extracted_mismatch,
)

from backend.registration.database import DATABASE_PATH, connect
from backend.verification.acquisition_matching import (
    find_acquisition_candidates,
    exact_court_match,
    normalize_name,
)


def search_saved_profile(email, database_path=DATABASE_PATH):
    with closing(connect(database_path)) as db:
        row = db.execute("""
            SELECT *
            FROM registrations
            WHERE account_email = ?
              AND status != 'deleted'
        """, (email.strip().lower(),)).fetchone()

    if row is None:
        return {"status": "profile_required", "candidates": []}

    profile = dict(row)

    records = find_acquisition_candidates(
        profile,
        include_last_name=True,
    )

    matches = [
        record for record in records
        if exact_court_match(record, profile)
    ]

    if len(matches) == 1:
        return {
            "status": "exact_match",
            "candidates": [],
            "source_url": matches[0]["source_url"],
        }

    last_name = normalize_name(profile.get("last_name"))

    candidates = [
        {
            "supervisor_id": record["supervisor_id"],
            "name": record["name"],
            "county": record["county"],
            "reasons": explain_extracted_mismatch({
                "county": record["county"],
                "state_code": record["state_code"],
                "normalized_records": [{
                    "name": record["name"],
                    "contact": {
                        "phones": [record["phone"]] if record["phone"] else [],
                        "emails": [record["email"]] if record["email"] else [],
                    },
                }],
            }, profile),
        }
        for record in records
        if last_name
        and normalize_county(record["county"])
            == normalize_county(profile.get("county"))
        and f" {last_name} " in (
            " " + normalize_name(record["name"]) + " "
        )
    ]

    return {
        "status": "candidates_found" if candidates else "not_found",
        "candidates": candidates,
    }
