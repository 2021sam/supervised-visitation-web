"""Integration tests for authorized-only directory regeneration."""

import sqlite3
import unittest

from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from backend.database.supervisors import list_supervisors
from backend.registration.database import initialize, connect
from backend.registration.travel_rates import save_travel_rates
from backend.registration.locations import save_locations
from backend.publication.rebuild import rebuild_directory
from backend.publication.clear_providers import PROVIDER_TABLES


SCHEMA = (
    Path(__file__).resolve().parents[2]
    / "backend"
    / "database"
    / "schema.sql"
)

ELIGIBILITY = (
    "backend.publication.registrations."
    "validate_publication_eligibility"
)


class TestDirectoryRebuild(unittest.TestCase):

    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)

        self.root = Path(directory.name)
        self.destination = self.root / "directory.db"
        self.registration = self.root / "registration.db"
        self.acquisition = self.root / "registry.db"

        initialize(self.registration)

        self.library = {
            "location_name": "Example Library",
            "address": "100 Main Street",
            "city": "Danville",
            "state_code": "CA",
            "zip_code": "94526",
            "location_type": "indoor",
            "location_fee": 0,
        }

        self.park = {
            **self.library,
            "location_name": "Example Park",
            "location_type": "outdoor",
            "location_fee": 20000,
        }

    def rebuild(self):
        return rebuild_directory(
            source_path=self.acquisition,
            destination_path=self.destination,
            registration_path=self.registration,
        )

    def eligible_rebuild(self):
        with patch(ELIGIBILITY, return_value=None):
            return self.rebuild()

    def rows(self, sql, parameters=()):
        with closing(sqlite3.connect(self.destination)) as db:
            return db.execute(sql, parameters).fetchall()

    def count(self, table):
        return self.rows(
            f"SELECT COUNT(*) FROM {table}"
        )[0][0]

    def update_registration(self, sql, parameters=()):
        with closing(connect(self.registration)) as db, db:
            db.execute(sql, parameters)

    def seed_registration(self, status="active"):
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
                    status,
                    typed_reports,
                    is_smoker
                )
                VALUES (
                    'provider@example.invalid',
                    CURRENT_TIMESTAMP,
                    'Registered', 'Provider',
                    'individual',
                    '9255550100',
                    'hidden', 'hidden',
                    '94526', 'CA', 'Contra Costa',
                    ?, 1, 0
                )
            """, (status,))

            registration_id = cursor.lastrowid

            save_travel_rates(db, registration_id, {
                "price_per_mile": 725,
                "driving_hourly_rate": 50000,
            })

            save_locations(
                db,
                registration_id,
                [self.library, self.park],
            )

        return registration_id

    def seed_legacy_directory(self):
        with closing(sqlite3.connect(self.destination)) as db:
            db.execute("PRAGMA foreign_keys = ON")
            db.executescript(SCHEMA.read_text())

            with db:
                db.execute("""
                    CREATE TABLE geographic_test (
                        zip_code TEXT PRIMARY KEY,
                        city TEXT NOT NULL
                    )
                """)

                db.execute("""
                    INSERT INTO geographic_test
                    VALUES ('94526', 'Danville')
                """)

                db.execute("""
                    INSERT INTO supervisors (
                        supervisor_id, name, phone, email
                    )
                    VALUES (
                        1,
                        'Legacy Acquired Provider',
                        '9255550199',
                        'legacy@example.invalid'
                    )
                """)

                db.execute("""
                    INSERT INTO supervisor_sources (
                        source_system, source_id, supervisor_id
                    )
                    VALUES ('court_acquisition', 1, 1)
                """)

                db.execute("""
                    INSERT INTO supervisor_courts (
                        supervisor_id, state_code, county
                    )
                    VALUES (1, 'CA', 'Contra Costa')
                """)

                db.execute("""
                    INSERT INTO supervisor_locations (
                        supervisor_id, location_name,
                        address, city, state_code, zip_code,
                        location_type, location_fee
                    )
                    VALUES (
                        1, 'Legacy Location',
                        '100 Main Street',
                        'Danville', 'CA', '94526',
                        'indoor', 0
                    )
                """)

    def test_empty_directory_supported(self):
        self.assertEqual(self.rebuild(), 0)
        self.assertTrue(self.destination.exists())

        for table in PROVIDER_TABLES:
            self.assertEqual(self.count(table), 0)

    def test_acquisition_database_not_required(self):
        self.assertFalse(self.acquisition.exists())
        self.assertEqual(self.rebuild(), 0)
        self.assertFalse(self.acquisition.exists())

    def test_acquisition_database_unchanged(self):
        original = b"Private acquisition data"
        self.acquisition.write_bytes(original)

        self.rebuild()

        self.assertEqual(
            self.acquisition.read_bytes(),
            original,
        )

    def test_legacy_acquired_records_removed(self):
        self.seed_legacy_directory()
        self.assertEqual(self.rebuild(), 0)

        for table in PROVIDER_TABLES:
            self.assertEqual(self.count(table), 0)

    def test_legacy_provider_marker_removed(self):
        self.seed_legacy_directory()
        self.rebuild()

        self.assertNotIn(
            b"Legacy Acquired Provider",
            self.destination.read_bytes(),
        )

        self.assertNotIn(
            b"legacy@example.invalid",
            self.destination.read_bytes(),
        )

    def test_geographic_data_preserved(self):
        self.seed_legacy_directory()
        self.rebuild()

        self.assertEqual(
            self.rows("SELECT * FROM geographic_test"),
            [("94526", "Danville")],
        )

    def test_unverified_active_registration_excluded(self):
        self.seed_registration()

        self.assertEqual(self.rebuild(), 0)
        self.assertEqual(self.count("supervisors"), 0)

    def test_hidden_registration_excluded(self):
        self.seed_registration("hidden")

        with patch(ELIGIBILITY, return_value=None) as gate:
            self.assertEqual(self.rebuild(), 0)
            gate.assert_not_called()

    def test_deleted_registration_excluded(self):
        self.seed_registration("deleted")

        with patch(ELIGIBILITY, return_value=None) as gate:
            self.assertEqual(self.rebuild(), 0)
            gate.assert_not_called()

    def test_incomplete_registration_excluded(self):
        self.seed_registration()

        self.update_registration("""
            UPDATE registrations
            SET first_name = ''
        """)

        with patch(ELIGIBILITY, return_value=None) as gate:
            self.assertEqual(self.rebuild(), 0)
            gate.assert_not_called()

    def test_eligible_registration_published(self):
        registration_id = self.seed_registration()

        self.assertEqual(self.eligible_rebuild(), 1)

        self.assertEqual(
            self.rows("""
                SELECT supervisor_id, name
                FROM supervisors
            """),
            [(-registration_id, "Registered Provider")],
        )

    def test_stable_ids_and_no_duplicates(self):
        registration_id = self.seed_registration()

        for _ in range(3):
            self.assertEqual(self.eligible_rebuild(), 1)

            self.assertEqual(
                self.rows("""
                    SELECT supervisor_id
                    FROM supervisors
                """),
                [(-registration_id,)],
            )

    def test_no_acquisition_source_associations(self):
        self.seed_legacy_directory()
        self.seed_registration()

        self.eligible_rebuild()

        self.assertEqual(
            self.count("supervisor_sources"),
            0,
        )

    def test_restricted_contact_fields_not_published(self):
        self.seed_registration()
        self.eligible_rebuild()

        self.assertEqual(
            self.rows("SELECT phone, email FROM supervisors"),
            [("", "")],
        )

    def test_hourly_rate_publication(self):
        registration_id = self.seed_registration()

        for amount in (75000, 85500, 0, None):
            with self.subTest(amount=amount):
                with closing(connect(self.registration)) as db, db:
                    save_travel_rates(db, registration_id, {
                        "hourly_rate": amount,
                    })

                self.eligible_rebuild()

                self.assertEqual(
                    self.rows("SELECT hourly_rate FROM supervisors"),
                    [(amount,)],
                )

    def test_travel_rates_preserved(self):
        self.seed_registration()
        self.eligible_rebuild()

        self.assertEqual(
            self.rows("""
                SELECT price_per_mile, driving_hourly_rate
                FROM supervisors
            """),
            [(725, 50000)],
        )

    def test_public_profile_fields_preserved(self):
        self.seed_registration()
        self.eligible_rebuild()

        self.assertEqual(
            self.rows("""
                SELECT typed_reports, is_smoker
                FROM supervisors
            """),
            [(1, 0)],
        )

    def test_preferred_locations_published(self):
        registration_id = self.seed_registration()
        self.eligible_rebuild()

        self.assertEqual(
            self.rows("""
                SELECT location_name, location_type, location_fee
                FROM supervisor_locations
                WHERE supervisor_id = ?
                ORDER BY location_name
            """, (-registration_id,)),
            [
                ("Example Library", "indoor", 0),
                ("Example Park", "outdoor", 20000),
            ],
        )

    def test_public_location_retrieval(self):
        registration_id = self.seed_registration()
        self.eligible_rebuild()

        with (
            patch(
                "backend.database.supervisors.DATABASE",
                self.destination,
            ),
            patch(
                "backend.database.supervisors.REGISTRATION_DATABASE",
                self.registration,
            ),
            patch(ELIGIBILITY, return_value=None),
        ):
            providers = list_supervisors()

        self.assertEqual(len(providers), 1)

        self.assertEqual(
            providers[0]["supervisor_id"],
            -registration_id,
        )

        self.assertEqual(
            providers[0]["preferred_locations"],
            [self.library, self.park],
        )

    def test_county_filtered_location_retrieval(self):
        registration_id = self.seed_registration()
        self.eligible_rebuild()

        with (
            patch(
                "backend.database.supervisors.DATABASE",
                self.destination,
            ),
            patch(
                "backend.database.supervisors.REGISTRATION_DATABASE",
                self.registration,
            ),
            patch(ELIGIBILITY, return_value=None),
        ):
            providers = list_supervisors(
                state_code="CA",
                county="Contra Costa",
            )

        self.assertEqual(len(providers), 1)

        self.assertEqual(
            providers[0]["supervisor_id"],
            -registration_id,
        )

        self.assertEqual(
            providers[0]["preferred_locations"],
            [self.library, self.park],
        )

    def test_hidden_provider_removed(self):
        self.seed_registration()
        self.eligible_rebuild()

        self.update_registration("""
            UPDATE registrations
            SET status = 'hidden'
        """)

        self.assertEqual(self.eligible_rebuild(), 0)

        for table in PROVIDER_TABLES:
            self.assertEqual(self.count(table), 0)

    def test_deleted_provider_removed(self):
        self.seed_registration()
        self.eligible_rebuild()

        self.update_registration("""
            UPDATE registrations
            SET status = 'deleted'
        """)

        self.assertEqual(self.eligible_rebuild(), 0)

        for table in PROVIDER_TABLES:
            self.assertEqual(self.count(table), 0)

    def test_previously_published_ineligible_provider_removed(self):
        self.seed_registration()
        self.assertEqual(self.eligible_rebuild(), 1)

        self.assertEqual(self.rebuild(), 0)

        for table in PROVIDER_TABLES:
            self.assertEqual(self.count(table), 0)

    def test_hidden_provider_restored_with_same_id(self):
        registration_id = self.seed_registration()
        self.eligible_rebuild()

        self.update_registration("""
            UPDATE registrations
            SET status = 'hidden'
        """)

        self.assertEqual(self.eligible_rebuild(), 0)

        self.update_registration("""
            UPDATE registrations
            SET status = 'active'
        """)

        self.assertEqual(self.eligible_rebuild(), 1)

        self.assertEqual(
            self.rows("SELECT supervisor_id FROM supervisors"),
            [(-registration_id,)],
        )

        self.assertEqual(
            self.count("supervisor_locations"),
            2,
        )

    def test_preferred_location_editing_and_removal(self):
        registration_id = self.seed_registration()
        self.eligible_rebuild()

        with closing(connect(self.registration)) as db, db:
            save_locations(db, registration_id, [
                {**self.park, "location_fee": 25000},
            ])

        self.eligible_rebuild()

        self.assertEqual(
            self.rows("""
                SELECT location_name, location_fee
                FROM supervisor_locations
            """),
            [("Example Park", 25000)],
        )

    def test_cleared_fields_and_zero_rates_preserved(self):
        registration_id = self.seed_registration()
        self.eligible_rebuild()

        with closing(connect(self.registration)) as db, db:
            db.execute("""
                UPDATE registrations
                SET typed_reports = NULL
            """)

            save_travel_rates(db, registration_id, {
                "price_per_mile": None,
                "driving_hourly_rate": 0,
            })

        self.eligible_rebuild()

        self.assertEqual(
            self.rows("""
                SELECT typed_reports,
                       price_per_mile,
                       driving_hourly_rate
                FROM supervisors
            """),
            [(None, None, 0)],
        )

    def test_private_registration_database_unchanged(self):
        self.seed_registration()
        before = self.registration.read_bytes()

        self.eligible_rebuild()
        self.rebuild()

        self.assertEqual(
            self.registration.read_bytes(),
            before,
        )

    def test_database_integrity(self):
        self.seed_legacy_directory()
        self.seed_registration()
        self.eligible_rebuild()

        self.assertEqual(
            self.rows("PRAGMA integrity_check"),
            [("ok",)],
        )

        self.assertEqual(
            self.rows("PRAGMA foreign_key_check"),
            [],
        )

    def test_failed_rebuild_preserves_previous_database(self):
        self.seed_registration()
        self.eligible_rebuild()

        before = self.destination.read_bytes()

        with patch(
            "backend.publication.rebuild.apply_merge_plan",
            side_effect=RuntimeError("Simulated rebuild failure"),
        ):
            with self.assertRaisesRegex(
                RuntimeError,
                "Simulated rebuild failure",
            ):
                self.eligible_rebuild()

        self.assertEqual(
            self.destination.read_bytes(),
            before,
        )


if __name__ == "__main__":
    unittest.main()
