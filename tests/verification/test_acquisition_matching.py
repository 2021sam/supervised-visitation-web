"""Tests for private acquisition candidate matching."""

import sqlite3
import tempfile
import unittest

from contextlib import closing
from pathlib import Path

from backend.verification.acquisition_matching import (
    normalize_name,
    registration_names,
    matching_evidence,
    find_acquisition_candidates,
)


class AcquisitionMatchingTests(unittest.TestCase):

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)

        self.path = Path(temp.name) / "registry.db"

        self.profile = {
            "first_name": "Example",
            "middle_name": None,
            "last_name": "Provider",
            "provider_type": "individual",
            "business_name": None,
            "account_email": "provider@example.invalid",
            "email_verified_at": "2026-11-30",
            "phone": "9255550100",
            "phone_verified_at": None,
            "state_code": "CA",
        }

        self.record = {
            "name": "Example Provider",
            "email": "provider@example.invalid",
            "phone": "(925) 555-0100",
        }

        with closing(sqlite3.connect(self.path)) as db, db:
            db.executescript("""
                CREATE TABLE courts (
                    court_id INTEGER PRIMARY KEY,
                    county TEXT,
                    court_url TEXT
                );

                CREATE TABLE search_results (
                    result_id INTEGER PRIMARY KEY,
                    court_id INTEGER,
                    url TEXT,
                    validation_status TEXT,
                    validated_at TEXT
                );

                CREATE TABLE supervisors (
                    supervisor_id INTEGER PRIMARY KEY,
                    court_id INTEGER,
                    result_id INTEGER,
                    name TEXT,
                    phone TEXT,
                    email TEXT
                );

                INSERT INTO courts VALUES (
                    1,
                    'Contra Costa',
                    'https://court.example.invalid'
                );

                INSERT INTO courts VALUES (
                    2,
                    'Alameda',
                    'https://other-court.example.invalid'
                );

                INSERT INTO search_results VALUES (
                    1,
                    1,
                    'https://court.example.invalid/providers.pdf',
                    'VALIDATED',
                    '2026-11-30'
                );

                INSERT INTO search_results VALUES (
                    2,
                    1,
                    'https://court.example.invalid/unconfirmed.pdf',
                    'UNCONFIRMED',
                    NULL
                );

                INSERT INTO search_results VALUES (
                    3,
                    2,
                    'https://other-court.example.invalid/providers.pdf',
                    'VALIDATED',
                    '2026-11-30'
                );
            """)

    def add_record(self, **changes):
        values = {
            "court_id": 1,
            "result_id": 1,
            **self.record,
            **changes,
        }

        with closing(sqlite3.connect(self.path)) as db, db:
            cursor = db.execute("""
                INSERT INTO supervisors (
                    court_id,
                    result_id,
                    name,
                    phone,
                    email
                )
                VALUES (?, ?, ?, ?, ?)
            """, (
                values["court_id"],
                values["result_id"],
                values["name"],
                values["phone"],
                values["email"],
            ))

            return cursor.lastrowid

    def candidates(self, **changes):
        return find_acquisition_candidates(
            {**self.profile, **changes},
            source_path=self.path,
        )

    def test_name_normalization(self):
        self.assertEqual(
            normalize_name("  EXAMPLE   Provider "),
            "example provider",
        )

    def test_unicode_name_normalization(self):
        self.assertEqual(
            normalize_name("Jose\u0301 Provider"),
            normalize_name("José Provider"),
        )

    def test_name_punctuation_normalization(self):
        self.assertEqual(
            normalize_name("Example-Provider"),
            "example provider",
        )

    def test_middle_name_optional(self):
        names = registration_names({
            **self.profile,
            "middle_name": "Middle",
        })

        self.assertEqual(
            names,
            {
                "example provider",
                "example middle provider",
            },
        )

    def test_agency_business_name_supported(self):
        self.add_record(name="Example Visitation Services")

        results = self.candidates(
            provider_type="agency",
            business_name="Example Visitation Services",
        )

        self.assertEqual(len(results), 1)

    def test_individual_business_name_not_used(self):
        self.add_record(name="Example Visitation Services")

        self.assertEqual(
            self.candidates(
                business_name="Example Visitation Services",
            ),
            [],
        )

    def test_verified_email_match(self):
        self.add_record(
            email="PROVIDER@example.invalid",
            phone=None,
        )

        results = self.candidates()

        self.assertEqual(len(results), 1)
        self.assertEqual(
            results[0]["matching_evidence"],
            ["verified_account_email"],
        )

    def test_unverified_email_not_sufficient(self):
        self.add_record(phone=None)

        self.assertEqual(
            self.candidates(email_verified_at=None),
            [],
        )

    def test_unverified_phone_candidate(self):
        self.add_record(email=None)

        results = self.candidates()

        self.assertEqual(
            results[0]["matching_evidence"],
            ["unverified_phone"],
        )

    def test_verified_phone_candidate(self):
        self.add_record(email=None)

        results = self.candidates(
            phone_verified_at="2026-11-30",
        )

        self.assertEqual(
            results[0]["matching_evidence"],
            ["verified_phone"],
        )

    def test_phone_country_code_normalization(self):
        self.add_record(
            email=None,
            phone="+1 (925) 555-0100",
        )

        self.assertEqual(len(self.candidates()), 1)

    def test_both_contact_matches_recorded(self):
        self.add_record()

        self.assertEqual(
            self.candidates()[0]["matching_evidence"],
            [
                "verified_account_email",
                "unverified_phone",
            ],
        )

    def test_name_only_rejected(self):
        self.add_record(
            phone=None,
            email=None,
        )

        self.assertEqual(self.candidates(), [])

    def test_different_name_rejected(self):
        self.add_record(name="Different Provider")

        self.assertEqual(self.candidates(), [])

    def test_different_contact_information_rejected(self):
        self.add_record(
            phone="4155550100",
            email="different@example.invalid",
        )

        self.assertEqual(self.candidates(), [])

    def test_unvalidated_directory_rejected(self):
        self.add_record(result_id=2)

        self.assertEqual(self.candidates(), [])

    def test_mismatched_court_source_rejected(self):
        self.add_record(
            court_id=1,
            result_id=3,
        )

        self.assertEqual(self.candidates(), [])

    def test_missing_directory_source_rejected(self):
        self.add_record(result_id=999)

        self.assertEqual(self.candidates(), [])

    def test_other_state_isolation(self):
        self.add_record()

        self.assertEqual(
            self.candidates(state_code="NY"),
            [],
        )

    def test_multiple_candidates_preserved(self):
        first_id = self.add_record()

        second_id = self.add_record(
            court_id=2,
            result_id=3,
        )

        results = self.candidates()

        self.assertEqual(
            [row["supervisor_id"] for row in results],
            [first_id, second_id],
        )

    def test_source_provenance_preserved(self):
        supervisor_id = self.add_record()

        result = self.candidates()[0]

        self.assertEqual(
            result["supervisor_id"],
            supervisor_id,
        )
        self.assertEqual(result["court_id"], 1)
        self.assertEqual(result["result_id"], 1)
        self.assertEqual(result["county"], "Contra Costa")
        self.assertEqual(result["state_code"], "CA")

        self.assertEqual(
            result["court_url"],
            "https://court.example.invalid",
        )

        self.assertEqual(
            result["source_url"],
            "https://court.example.invalid/providers.pdf",
        )

        self.assertEqual(
            result["validated_at"],
            "2026-11-30",
        )

    def test_source_database_unchanged(self):
        self.add_record()

        before = self.path.read_bytes()

        self.candidates()

        self.assertEqual(
            self.path.read_bytes(),
            before,
        )

    def test_missing_database_not_created(self):
        missing = self.path.parent / "missing.db"

        with self.assertRaises(sqlite3.OperationalError):
            find_acquisition_candidates(
                self.profile,
                source_path=missing,
            )

        self.assertFalse(missing.exists())

    def test_candidate_does_not_imply_approval(self):
        self.add_record()

        result = self.candidates()[0]

        self.assertNotIn("approved", result)
        self.assertNotIn("approved_at", result)
        self.assertNotIn("verification_method", result)

    def test_matching_function_requires_name(self):
        evidence = matching_evidence(
            {**self.record, "name": None},
            self.profile,
        )

        self.assertEqual(evidence, [])


if __name__ == "__main__":
    unittest.main()
