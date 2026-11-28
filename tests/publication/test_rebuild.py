import sqlite3
import unittest

from unittest.mock import patch
from backend.database.supervisors import list_supervisors

from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from backend.registration.database import initialize, connect
from backend.registration.travel_rates import save_travel_rates
from backend.registration.locations import save_locations
from backend.publication.rebuild import rebuild_directory


class TestDirectoryRebuild(unittest.TestCase):

    def test_registration_lifecycle(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            destination = root / "directory.db"
            registration = root / "registration.db"

            initialize(registration)

            def rebuild():
                return rebuild_directory(
                    destination_path=destination,
                    registration_path=registration,
                )

            rebuild()

            with closing(sqlite3.connect(destination)) as db:
                email, = db.execute("""
                    SELECT email
                    FROM supervisors
                    WHERE TRIM(email) != ''
                    GROUP BY LOWER(TRIM(email))
                    HAVING COUNT(*) = 1
                    LIMIT 1
                """).fetchone()

                original = db.execute("""
                    SELECT supervisor_id, name, phone, email
                    FROM supervisors
                    WHERE email = ?
                """, (email,)).fetchone()

            supervisor_id = original[0]

            with closing(connect(registration)) as db:
                with db:
                    db.execute("""
                        INSERT INTO registrations (
                            account_email, email_verified_at,
                            first_name, last_name,
                            status, last_published_at,
                            phone, phone_visibility,
                            typed_reports, is_smoker
                        )
                        VALUES (
                            ?, CURRENT_TIMESTAMP,
                            'Updated', 'Provider',
                            'active', CURRENT_TIMESTAMP,
                            '9255550100', 'hidden',
                            1, 0
                        )
                    """, (email,))

                    save_travel_rates(db, 1, {
                        "price_per_mile": 725,
                        "driving_hourly_rate": 50000,
                    })

                    db.execute("""
                        INSERT INTO registrations (
                            account_email, email_verified_at,
                            first_name, last_name,
                            state_code, county, status
                        )
                        VALUES (
                            'independent@example.invalid',
                            CURRENT_TIMESTAMP,
                            'Independent', 'Provider',
                            'CA', 'Alameda', 'active'
                        )
                    """)

            library = {
                "location_name": "Example Library",
                "address": "100 Main Street",
                "city": "Danville",
                "state_code": "CA",
                "zip_code": "94526",
                "location_type": "indoor",
                "location_fee": 0,
            }

            park = {
                **library,
                "location_name": "Example Park",
                "location_type": "outdoor",
                "location_fee": 20000,
            }

            with closing(connect(registration)) as db:
                with db:
                    save_locations(db, 1, [library, park])
                    save_locations(db, 2, [library])

            private_before = registration.read_bytes()

            for _ in range(2):
                rebuild()

                with closing(sqlite3.connect(destination)) as db:
                    updated = db.execute("""
                        SELECT name, phone, email,
                               typed_reports, is_smoker,
                               price_per_mile,
                               driving_hourly_rate
                        FROM supervisors
                        WHERE supervisor_id = ?
                    """, (supervisor_id,)).fetchone()

                    self.assertEqual(updated, (
                        "Updated Provider", "", "",
                        1, 0, 725, 50000,
                    ))

                    self.assertEqual(db.execute("""
                        SELECT name FROM supervisors
                        WHERE supervisor_id = -2
                    """).fetchone(), ("Independent Provider",))

            self.assertEqual(
                registration.read_bytes(), private_before
            )

            with closing(sqlite3.connect(destination)) as db:
                self.assertEqual(db.execute("""
                    SELECT location_name, location_type, location_fee
                    FROM supervisor_locations
                    WHERE supervisor_id = ?
                    ORDER BY location_name
                """, (supervisor_id,)).fetchall(), [
                    ("Example Library", "indoor", 0),
                    ("Example Park", "outdoor", 20000),
                ])

                self.assertEqual(db.execute("""
                    SELECT COUNT(*) FROM supervisor_locations
                    WHERE supervisor_id = -2
                """).fetchone()[0], 1)

                self.assertEqual(db.execute("""
                    SELECT COUNT(*) FROM supervisor_locations
                """).fetchone()[0], 3)

            with patch(
                "backend.database.supervisors.DATABASE",
                destination,
            ):
                providers = {
                    provider["supervisor_id"]: provider
                    for provider in list_supervisors()
                }

                self.assertEqual(
                    providers[supervisor_id]["preferred_locations"],
                    [library, park],
                )

                self.assertEqual(
                    providers[-2]["preferred_locations"],
                    [library],
                )

                for provider_id, provider in providers.items():
                    if provider_id not in (supervisor_id, -2):
                        self.assertEqual(
                            provider["preferred_locations"], []
                        )

                county_providers = list_supervisors(
                    state_code="CA",
                    county="Alameda",
                )

                independent = next(
                    provider for provider in county_providers
                    if provider["supervisor_id"] == -2
                )

                self.assertEqual(
                    independent["preferred_locations"],
                    [library],
                )

            print("Public location retrieval: PASSED")
            print("County-filtered location retrieval: PASSED")
            print("Imported providers without locations: PASSED")

            print("Preferred locations and duplicate prevention: PASSED")
            print("Repeated publication and stable IDs: PASSED")
            print("Registered data precedence: PASSED")
            print("Restricted contact protection: PASSED")
            print("Travel rates: PASSED")

            with closing(connect(registration)) as db:
                with db:
                    db.execute("""
                        UPDATE registrations
                        SET status = 'hidden'
                        WHERE registration_id = 1
                    """)

                    db.execute("""
                        UPDATE registrations
                        SET status = 'deleted'
                        WHERE registration_id = 2
                    """)

            rebuild()

            with closing(sqlite3.connect(destination)) as db:
                self.assertEqual(db.execute("""
                    SELECT name, phone, email
                    FROM supervisors
                    WHERE supervisor_id = ?
                """, (supervisor_id,)).fetchone(), ("", "", ""))

                self.assertEqual(db.execute("""
                    SELECT COUNT(*)
                    FROM supervisor_courts
                    WHERE supervisor_id = ?
                """, (supervisor_id,)).fetchone()[0], 0)

                self.assertEqual(db.execute("""
                    SELECT COUNT(*)
                    FROM supervisors
                    WHERE supervisor_id = -2
                """).fetchone()[0], 0)

            with closing(sqlite3.connect(destination)) as db:
                self.assertEqual(db.execute("""
                    SELECT COUNT(*) FROM supervisor_locations
                """).fetchone()[0], 0)

            print("Hidden and deleted provider locations removed: PASSED")
            print("Hidden acquired listing: PASSED")
            print("Deleted independent listing: PASSED")

            with closing(connect(registration)) as db:
                with db:
                    db.execute("""
                        UPDATE registrations
                        SET status = 'active',
                            first_name = 'Restored',
                            typed_reports = NULL
                        WHERE registration_id = 1
                    """)

                    save_travel_rates(db, 1, {
                        "price_per_mile": None,
                        "driving_hourly_rate": 0,
                    })

            rebuild()

            with closing(sqlite3.connect(destination)) as db:
                self.assertEqual(db.execute("""
                    SELECT name, typed_reports,
                           price_per_mile, driving_hourly_rate
                    FROM supervisors
                    WHERE supervisor_id = ?
                """, (supervisor_id,)).fetchone(), (
                    "Restored Provider", None, None, 0,
                ))

                self.assertGreater(db.execute("""
                    SELECT COUNT(*)
                    FROM supervisor_courts
                    WHERE supervisor_id = ?
                """, (supervisor_id,)).fetchone()[0], 0)

                self.assertEqual(
                    db.execute("PRAGMA integrity_check").fetchone()[0],
                    "ok",
                )

                self.assertEqual(
                    db.execute("PRAGMA foreign_key_check").fetchall(),
                    [],
                )

            with closing(sqlite3.connect(destination)) as db:
                self.assertEqual(db.execute("""
                    SELECT COUNT(*) FROM supervisor_locations
                    WHERE supervisor_id = ?
                """, (supervisor_id,)).fetchone()[0], 2)

            print("Preferred location restoration: PASSED")

            with closing(connect(registration)) as db:
                with db:
                    save_locations(db, 1, [
                        {**park, "location_fee": 25000}
                    ])

            rebuild()

            with closing(sqlite3.connect(destination)) as db:
                self.assertEqual(db.execute("""
                    SELECT location_name, location_fee
                    FROM supervisor_locations
                    WHERE supervisor_id = ?
                """, (supervisor_id,)).fetchall(), [
                    ("Example Park", 25000),
                ])

            print("Preferred location editing and removal: PASSED")
            print("Hidden provider restoration: PASSED")
            print("Original provider ID preservation: PASSED")
            print("Cleared field preservation: PASSED")
            print("Database integrity: PASSED")
            print("Production data modified: NO")


if __name__ == "__main__":
    unittest.main()
