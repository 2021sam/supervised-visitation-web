from backend.verification.acquisition_matching import normalize_county, court_name_matches

"""Reuse acquisition extraction for submitted court directory URLs."""

import sqlite3

from contextlib import closing
from pathlib import Path
from urllib.parse import urlsplit

from backend.importers.supervisors import SOURCE
from backend.verification.acquisition_client import extract_directory
from backend.verification.acquisition_matching import normalize_name


def extract_submitted_directory(url, profile, source_path=SOURCE):
    if profile.get("state_code") != "CA":
        return {"status": "manual_review"}

    parsed = urlsplit(url)

    if parsed.scheme != "https" or not parsed.hostname:
        return {"status": "manual_review"}

    path = Path(source_path).resolve()

    with closing(sqlite3.connect(
        path.as_uri() + "?mode=ro",
        uri=True,
    )) as db:
        courts = db.execute("""
            SELECT county, court_url FROM courts
        """).fetchall()

    for county, court_url in courts:
        if normalize_county(county) != normalize_county(
            profile.get("county")
        ):
            continue

        authorized_host = urlsplit(court_url).hostname

        if parsed.hostname != authorized_host:
            continue

        result = extract_directory(url, authorized_host)

        return {
            **result,
            "county": county,
            "state_code": "CA",
        }

    return {"status": "manual_review"}


def extract_saved_directory(email, database_path=None):
    from backend.registration.database import DATABASE_PATH, connect

    with closing(connect(database_path or DATABASE_PATH)) as db:
        row = db.execute("""
            SELECT r.*, v.court_directory_url
            FROM registrations r
            JOIN provider_verifications v
              ON v.account_email = r.account_email
            WHERE r.account_email = ?
              AND r.status != 'deleted'
              AND v.court_listed = 'yes'
        """, (email.strip().lower(),)).fetchone()

    if row is None or not row["court_directory_url"]:
        return {"status": "manual_review"}

    return extract_submitted_directory(
        row["court_directory_url"],
        dict(row),
    )


def find_exact_extracted_match(result, profile):
    from backend.verification.acquisition_matching import exact_court_match

    if result.get("directory_validated") is not True:
        return None

    matches = []

    for record in result.get("normalized_records", []):
        contact = record.get("contact") or {}

        for phone in contact.get("phones", []):
            for email in contact.get("emails", []):
                candidate = {
                    "name": record.get("name"),
                    "phone": phone,
                    "email": email,
                    "county": result.get("county"),
                    "state_code": result.get("state_code"),
                }

                if exact_court_match(candidate, profile):
                    if candidate not in matches:
                        matches.append(candidate)

    return matches[0] if len(matches) == 1 else None


def explain_extracted_mismatch(result, profile):
    from backend.verification.acquisition_matching import (
        normalize_email,
        normalize_phone,
    )

    name = normalize_name(
        f"{profile.get('first_name') or ''} "
        f"{profile.get('middle_name') or ''} "
        f"{profile.get('last_name') or ''}"
    )

    records = [
        record
        for record in result.get("normalized_records", [])
        if court_name_matches(record.get("name"), profile)
    ]

    if not records:
        return ["Exact supervisor name not found in directory."]

    reasons = []

    for record in records:
        contact = record.get("contact") or {}
        mismatches = []

        for field, values, expected, normalize in (
            ("Phone", contact.get("phones", []),
             profile.get("phone"), normalize_phone),
            ("Email", contact.get("emails", []),
             profile.get("account_email"), normalize_email),
        ):
            expected = normalize(expected)
            listed = {normalize(value) for value in values}
            listed.discard(None)
            listed.discard("")

            if not expected:
                mismatches.append(f"{field} missing from profile.")
            elif not listed:
                mismatches.append(f"{field} missing from directory.")
            elif expected not in listed:
                mismatches.append(f"{field} does not match.")

        if normalize_county(result.get("county")) != normalize_county(
            profile.get("county")
        ):
            mismatches.append("County does not match.")

        if result.get("state_code") != profile.get("state_code"):
            mismatches.append("State does not match.")

        reasons.append(mismatches)

    return min(reasons, key=len) or [
        "A unique exact supervisor match could not be established."
    ]
