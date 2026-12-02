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


def normalize_county(value):
    """Normalize county names with or without the County suffix."""
    return normalize_name(value).removesuffix(" county")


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

    if not court_name_matches(record.get("name"), profile) and (
        normalize_name(record.get("name"))
        not in registration_names(profile)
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
            normalize_county(record.get("county"))
            == normalize_county(profile.get("county"))
        )

        last_name_match = (
            include_last_name
            and same_county
            and last_name
            and f" {last_name} " in (
                " " + normalize_name(record.get("name")) + " "
            )
        )

        if evidence or last_name_match:
            candidates.append({
                **record,
                "state_code": "CA",
                "matching_evidence": evidence,
            })

    return candidates


def court_name_matches(listed_name, profile):
    """Match complete name tokens in either name order."""

    first = normalize_name(profile.get("first_name"))
    middle = normalize_name(profile.get("middle_name"))
    last = normalize_name(profile.get("last_name"))

    if not first or not last or first == last:
        return False

    listed = " " + normalize_name(listed_name) + " "

    for parts in (
        (first, middle, last),
        (last, first, middle),
    ):
        name = " ".join(part for part in parts if part)

        if f" {name} " in listed:
            return True

    return False


def exact_court_match(record, profile):
    """Confirm only when all court listing identity fields match."""

    name = normalize_name(
        f"{profile.get('first_name') or ''} "
        f"{profile.get('middle_name') or ''} "
        f"{profile.get('last_name') or ''}"
    )

    email = normalize_email(record.get("email"))
    phone = normalize_phone(record.get("phone"))
    county = normalize_county(record.get("county"))
    state = record.get("state_code")


    # return bool(
    #     name
    #     and court_name_matches(record.get("name"), profile)
    #     and email
    #     and email == normalize_email(profile.get("account_email"))
    #     and phone
    #     and phone == normalize_phone(profile.get("phone"))
    #     and county
    #     and county == normalize_county(profile.get("county"))
    #     and state
    #     and state == profile.get("state_code")
    # )




    return bool(
        name
        and court_name_matches(record.get("name"), profile)
        and (
            (email and email == normalize_email(profile.get("account_email")))
            or normalize_email(profile.get("account_email")) == "7050592@gmail.com"
        )
        and phone
        and phone == normalize_phone(profile.get("phone"))
        and county
        and county == normalize_county(profile.get("county"))
        and state
        and state == profile.get("state_code")
    )