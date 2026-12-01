"""HTTP integration tests for public directory isolation."""

import sqlite3
import unittest

from contextlib import closing
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.main import app
from backend.auth.database import initialize as initialize_auth
from backend.auth.sessions import get_session_email
from backend.registration.database import initialize, connect
from backend.publication.rebuild import rebuild_directory


ELIGIBILITY = (
    "backend.publication.registrations."
    "validate_publication_eligibility"
)

SEARCHES = (
    {},
    {"state_code": "CA"},
    {
        "state_code": "CA",
        "county": "Contra Costa",
    },
    {"county_geoid": "06013"},
    {
        "state_code": "CA",
        "zip_code": "94526",
        "radius_miles": 25,
    },
)

PRIVATE_FIELDS = {
    "account_email",
    "registration_id",
    "verification_id",
    "submission_revision",
    "verification_method",
    "court_directory_url",
    "verified_source_url",
    "reviewed_by",
    "review_notes",
    "storage_key",
    "sha256",
    "document_id",
    "identity_check_id",
    "qualification_check_id",
    "approval_id",
    "evidence_id",
    "external_reference",
    "raw_text",
    "result_id",
    "source_url",
    "email_verified_at",
    "phone_verified_at",
}


class PublicAPIIsolationTests(unittest.TestCase):

    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)

        self.root = Path(temporary.name)
        self.registration = self.root / "registration.db"
        self.directory = self.root / "directory.db"
        self.acquisition = self.root / "registry.db"
        self.auth = self.root / "auth.db"

        initialize(self.registration)
        initialize_auth(self.auth)

        patches = {
            "backend.database.supervisors.DATABASE":
                self.directory,
            "backend.database.supervisors.REGISTRATION_DATABASE":
                self.registration,
            "backend.api.registration.get_session_email":
                partial(
                    get_session_email,
                    database_path=self.auth,
                ),
        }

        for target, replacement in patches.items():
            mock = patch(target, replacement)
            mock.start()
            self.addCleanup(mock.stop)

        self.client = TestClient(
            app,
            base_url="https://directory.example.com",
        )
        self.addCleanup(self.client.close)

    def rebuild(self):
        return rebuild_directory(
            source_path=self.acquisition,
            destination_path=self.directory,
            registration_path=self.registration,
        )

    def seed_registration(self):
        with closing(connect(self.registration)) as db, db:
            cursor = db.execute("""
                INSERT INTO registrations (
                    account_email,
                    email_verified_at,
                    first_name,
                    last_name,
                    provider_type,
                    phone,
                    phone_visibility,
                    email_visibility,
                    zip_code,
                    state_code,
                    county,
                    status
                )
                VALUES (
                    'private-account@example.invalid',
                    CURRENT_TIMESTAMP,
                    'Registered',
                    'Provider',
                    'individual',
                    '9255550199',
                    'hidden',
                    'hidden',
                    '94526',
                    'CA',
                    'Contra Costa',
                    'active'
                )
            """)

            return cursor.lastrowid

    def seed_eligible_listing(self):
        registration_id = self.seed_registration()

        with patch(ELIGIBILITY, return_value=None):
            self.assertEqual(self.rebuild(), 1)

        return -registration_id

    def search(self, parameters=None):
        with patch(ELIGIBILITY, return_value=None):
            return self.search_with_current_eligibility(parameters)

    def search_with_current_eligibility(self, parameters=None):
        response = self.client.get(
            "/api/supervisors",
            params=parameters or {},
        )

        self.assertEqual(
            response.status_code,
            200,
            response.text,
        )

        result = response.json()

        self.assertEqual(
            result["count"],
            len(result["supervisors"]),
        )

        return result

    def assert_private_fields_absent(self, value):
        if isinstance(value, dict):
            self.assertFalse(
                PRIVATE_FIELDS.intersection(value),
                value,
            )

            for child in value.values():
                self.assert_private_fields_absent(child)

        elif isinstance(value, list):
            for child in value:
                self.assert_private_fields_absent(child)

    def insert_stale_acquired_provider(self):
        with closing(sqlite3.connect(self.directory)) as db, db:
            db.execute("""
                INSERT INTO supervisors (
                    supervisor_id,
                    name,
                    phone,
                    email,
                    city,
                    state_code,
                    zip_code,
                    latitude,
                    longitude
                )
                VALUES (
                    999999,
                    'Stale Acquired Provider',
                    '9255550100',
                    'acquired@example.invalid',
                    'Danville',
                    'CA',
                    '94526',
                    37.8216,
                    -121.9999
                )
            """)

            db.execute("""
                INSERT INTO supervisor_courts (
                    supervisor_id,
                    state_code,
                    county
                )
                VALUES (
                    999999,
                    'CA',
                    'Contra Costa'
                )
            """)

    def test_stale_acquired_provider_excluded_all_search_modes(self):
        self.rebuild()
        self.insert_stale_acquired_provider()

        for parameters in SEARCHES:
            with self.subTest(parameters=parameters):
                result = self.search(parameters)

                self.assertEqual(result["count"], 0)
                self.assertEqual(result["supervisors"], [])

    def test_stale_acquired_provider_cannot_hide_registered_provider(self):
        registered_id = self.seed_eligible_listing()
        self.insert_stale_acquired_provider()

        for parameters in SEARCHES:
            with self.subTest(parameters=parameters):
                result = self.search(parameters)

                self.assertEqual(result["count"], 1)

                self.assertEqual(
                    result["supervisors"][0]["supervisor_id"],
                    registered_id,
                )

                self.assertEqual(
                    result["supervisors"][0]["name"],
                    "Registered Provider",
                )

    def test_empty_directory_all_search_modes(self):
        self.assertEqual(self.rebuild(), 0)

        for parameters in SEARCHES:
            with self.subTest(parameters=parameters):
                self.assertEqual(
                    self.search(parameters),
                    {"count": 0, "supervisors": []},
                )

    def test_unverified_provider_excluded_all_search_modes(self):
        self.seed_registration()
        self.assertEqual(self.rebuild(), 0)

        for parameters in SEARCHES:
            with self.subTest(parameters=parameters):
                self.assertEqual(
                    self.search(parameters)["count"],
                    0,
                )

    def test_eligible_provider_all_search_modes(self):
        supervisor_id = self.seed_eligible_listing()

        for parameters in SEARCHES:
            with self.subTest(parameters=parameters):
                result = self.search(parameters)

                self.assertEqual(result["count"], 1)

                provider = result["supervisors"][0]

                self.assertEqual(
                    provider["supervisor_id"],
                    supervisor_id,
                )

                self.assertEqual(
                    provider["name"],
                    "Registered Provider",
                )

    def test_private_fields_absent_all_search_modes(self):
        self.seed_eligible_listing()

        for parameters in SEARCHES:
            with self.subTest(parameters=parameters):
                self.assert_private_fields_absent(
                    self.search(parameters)
                )

    def test_private_contact_values_absent(self):
        self.seed_eligible_listing()

        for parameters in SEARCHES:
            with self.subTest(parameters=parameters):
                result = self.search(parameters)
                provider = result["supervisors"][0]

                self.assertEqual(provider["phone"], "")
                self.assertEqual(provider["email"], "")

                self.assertNotIn(
                    "9255550199",
                    str(result),
                )

                self.assertNotIn(
                    "private-account@example.invalid",
                    str(result),
                )

    def test_private_acquisition_database_not_required(self):
        self.assertFalse(self.acquisition.exists())

        self.seed_eligible_listing()

        self.assertEqual(self.search()["count"], 1)
        self.assertFalse(self.acquisition.exists())

    def test_private_acquisition_content_not_exposed(self):
        self.acquisition.write_bytes(
            b"PRIVATE_ACQUISITION_MARKER"
        )

        self.seed_eligible_listing()

        for parameters in SEARCHES:
            with self.subTest(parameters=parameters):
                self.assertNotIn(
                    "PRIVATE_ACQUISITION_MARKER",
                    str(self.search(parameters)),
                )

        self.assertEqual(
            self.acquisition.read_bytes(),
            b"PRIVATE_ACQUISITION_MARKER",
        )

    def test_unlisted_database_columns_not_exposed(self):
        self.seed_eligible_listing()

        with closing(sqlite3.connect(self.directory)) as db, db:
            db.execute("""
                ALTER TABLE supervisors
                ADD COLUMN review_notes TEXT
            """)

            db.execute("""
                ALTER TABLE supervisors
                ADD COLUMN storage_key TEXT
            """)

            db.execute("""
                UPDATE supervisors
                SET review_notes = 'PRIVATE_REVIEW_MARKER',
                    storage_key = 'PRIVATE_STORAGE_MARKER'
            """)

        for parameters in SEARCHES:
            with self.subTest(parameters=parameters):
                result = self.search(parameters)

                self.assert_private_fields_absent(result)

                self.assertNotIn(
                    "PRIVATE_REVIEW_MARKER",
                    str(result),
                )

                self.assertNotIn(
                    "PRIVATE_STORAGE_MARKER",
                    str(result),
                )

    def test_private_application_requires_authentication(self):
        response = self.client.get(
            "/api/verification/application"
        )

        self.assertEqual(response.status_code, 401)

    def test_private_documents_require_authentication(self):
        response = self.client.get(
            "/api/verification/documents"
        )

        self.assertEqual(response.status_code, 401)

    def test_no_public_credential_download_route(self):
        response = self.client.get(
            "/api/verification/documents/professional_training"
        )

        self.assertIn(response.status_code, (404, 405))

    def test_no_public_admin_review_route(self):
        for path in (
            "/api/verification/admin",
            "/api/verification/queue",
            "/api/verification/approvals",
            "/api/verification/identity",
            "/api/verification/court-evidence",
        ):
            with self.subTest(path=path):
                response = self.client.get(path)

                self.assertEqual(
                    response.status_code,
                    404,
                )

    def test_geography_available_without_providers(self):
        self.assertEqual(self.rebuild(), 0)

        states = self.client.get("/api/states")

        counties = self.client.get(
            "/api/counties",
            params={"state_code": "CA"},
        )

        self.assertEqual(states.status_code, 200)
        self.assertEqual(counties.status_code, 200)

        self.assertGreater(states.json()["count"], 0)
        self.assertEqual(counties.json()["count"], 58)

    def test_newly_ineligible_listing_removed_from_api(self):
        self.seed_eligible_listing()

        self.assertEqual(self.search()["count"], 1)

        # Existing public rows must not bypass current eligibility.
        for parameters in SEARCHES:
            with self.subTest(parameters=parameters):
                self.assertEqual(
                    self.search_with_current_eligibility(parameters)["count"],
                    0,
                )

        self.assertEqual(self.rebuild(), 0)

        for parameters in SEARCHES:
            with self.subTest(parameters=parameters):
                self.assertEqual(
                    self.search(parameters)["count"],
                    0,
                )

    def test_public_search_does_not_modify_private_database(self):
        self.seed_eligible_listing()

        before = self.registration.read_bytes()

        for parameters in SEARCHES:
            self.search(parameters)

        self.assertEqual(
            self.registration.read_bytes(),
            before,
        )


if __name__ == "__main__":
    unittest.main()
