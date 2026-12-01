"""Find private acquisition candidates for professional verification."""

import sqlite3
import unicodedata

from contextlib import closing
from pathlib import Path

from backend.importers.supervisors import SOURCE
from backend.publication.matching import (
    normalize_email,
    normalize_phone,
)


def normalize_name(value):
    """Normalize a provider name for conservative comparison."""

    value = unicodedata.normalize(
        "NFKC",
        value or "",
    ).casefold()

    return " ".join(
        "".join(
            character if character.isalnum() else " "
            for character in value
        ).split()
    )


def registration_names(profile):
    """Return acceptable registered individual or agency names."""

    names = set()

    first = profile.get("first_name") or ""
    middle = profile.get("middle_name") or ""
    last = profile.get("last_name") or ""

    names.add(normalize_name(f"{first} {last}"))
    names.add(normalize_name(f"{first} {middle} {last}"))

    if profile.get("provider_type") == "agency":
        names.add(
            normalize_name(profile.get("business_name"))
        )

    return names - {""}


def matching_evidence(record, profile):
    """Identify matching names and contact information."""

    if normalize_name(record.get("name")) not in (
        registration_names(profile)
    ):
        return []

    evidence = []

    acquired_email = normalize_email(record.get("email"))

    if (
        acquired_email
        and profile.get("email_verified_at")
        and acquired_email == normalize_email(
            profile.get("account_email")
        )
    ):
        evidence.append("verified_account_email")

    acquired_phone = normalize_phone(record.get("phone"))
    registered_phone = normalize_phone(profile.get("phone"))

    if (
        acquired_phone
        and acquired_phone == registered_phone
    ):
        evidence.append(
            "verified_phone"
            if profile.get("phone_verified_at")
            else "unverified_phone"
        )

    return evidence


def find_acquisition_candidates(
    profile,
    source_path=SOURCE,
    *,
    include_last_name=False,
):
    """Return private candidates, never professional approval."""

    # The current acquisition registry contains California courts.
    if profile.get("state_code") != "CA":
        return []

    source_path = Path(source_path).resolve()

    with closing(sqlite3.connect(
        source_path.as_uri() + "?mode=ro",
        uri=True,
    )) as db:
        db.row_factory = sqlite3.Row

        records = db.execute("""
            SELECT
                s.supervisor_id,
                s.court_id,
                s.result_id,
                s.name,
                s.phone,
                s.email,
                c.county,
                c.court_url,
                r.url AS source_url,
                r.validated_at
            FROM supervisors s
            JOIN courts c
              ON c.court_id = s.court_id
            JOIN search_results r
              ON r.result_id = s.result_id
             AND r.court_id = s.court_id
            WHERE r.validation_status = 'VALIDATED'
              AND TRIM(s.name) != ''
              AND (
                  TRIM(s.phone) != ''
                  OR TRIM(s.email) != ''
              )
            ORDER BY s.supervisor_id
        """).fetchall()

    candidates = []

    for row in records:
        record = dict(row)

        evidence = matching_evidence(record, profile)

        last_name = normalize_name(profile.get("last_name"))

        same_county = (
            normalize_name(record.get("county"))
            == normalize_name(profile.get("county"))
        )

        last_name_match = (
            include_last_name
            and same_county
            and last_name
            and normalize_name(record.get("name")).endswith(
                " " + last_name
            )
        )

        if evidence or last_name_match:
            candidates.append({
                **record,
                "state_code": "CA",
                "matching_evidence": evidence,
            })

    return candidates


def exact_court_match(record, profile):
    """Confirm only when all court listing identity fields match."""

    name = normalize_name(
        f"{profile.get('first_name') or ''} "
        f"{profile.get('middle_name') or ''} "
        f"{profile.get('last_name') or ''}"
    )

    email = normalize_email(record.get("email"))
    phone = normalize_phone(record.get("phone"))
    county = normalize_name(record.get("county"))
    state = record.get("state_code")

    return bool(
        name
        and name == normalize_name(record.get("name"))
        and email
        and email == normalize_email(profile.get("account_email"))
        and phone
        and phone == normalize_phone(profile.get("phone"))
        and county
        and county == normalize_name(profile.get("county"))
        and state
        and state == profile.get("state_code")
    )
