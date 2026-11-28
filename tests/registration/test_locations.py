"""Tests for provider preferred visitation locations."""

import sqlite3
import unittest

from backend.registration.database import SCHEMA_PATH
from backend.registration.locations import (
    read_locations,
    save_locations,
    validate_location,
)


def location(**changes):
    return {
        "location_name": "Example Library",
        "address": "100 Main Street",
        "city": "Danville",
        "state_code": "CA",
        "zip_code": "94526",
        "location_type": "indoor",
        "location_fee": 20000,
        **changes,
    }


class LocationTests(unittest.TestCase):

    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(
            SCHEMA_PATH.read_text(encoding="utf-8")
        )

        self.db.executemany("""
            INSERT INTO registrations (
                registration_id, account_email
            )
            VALUES (?, ?)
        """, [
            (1, "provider1@example.com"),
            (2, "provider2@example.com"),
        ])

    def test_no_locations(self):
        self.assertEqual(read_locations(self.db, 1), [])

    def test_multiple_locations(self):
        locations = [
            location(
                location_name=f"Location {number}",
                location_fee=number * 1000,
            )
            for number in range(10)
        ]

        save_locations(self.db, 1, locations)

        self.assertEqual(
            read_locations(self.db, 1), locations
        )

    def test_location_fees(self):
        for fee in (None, 0, 20000, 25500):
            with self.subTest(fee=fee):
                save_locations(self.db, 1, [
                    location(location_fee=fee)
                ])

                self.assertEqual(
                    read_locations(self.db, 1)[0]["location_fee"],
                    fee,
                )

    def test_edit_location(self):
        save_locations(self.db, 1, [location()])

        updated = location(
            location_name="Example Park",
            location_type="outdoor",
            location_fee=10000,
        )

        save_locations(self.db, 1, [updated])

        self.assertEqual(
            read_locations(self.db, 1), [updated]
        )

    def test_remove_location(self):
        first = location()
        second = location(location_name="Example Park")

        save_locations(self.db, 1, [first, second])
        save_locations(self.db, 1, [second])

        self.assertEqual(
            read_locations(self.db, 1), [second]
        )

    def test_remove_all_locations(self):
        save_locations(self.db, 1, [location()])
        save_locations(self.db, 1, [])

        self.assertEqual(read_locations(self.db, 1), [])

    def test_provider_isolation(self):
        first = location()
        second = location(location_name="Another Library")

        save_locations(self.db, 1, [first])
        save_locations(self.db, 2, [second])
        save_locations(self.db, 1, [])

        self.assertEqual(read_locations(self.db, 1), [])
        self.assertEqual(
            read_locations(self.db, 2), [second]
        )

    def test_normalization(self):
        result = validate_location(location(
            location_name="  Example Library  ",
            state_code="ca",
            location_type="INDOOR",
            zip_code="01234",
        ))

        self.assertEqual(
            result["location_name"], "Example Library"
        )
        self.assertEqual(result["state_code"], "CA")
        self.assertEqual(result["location_type"], "indoor")
        self.assertEqual(result["zip_code"], "01234")

    def test_invalid_location(self):
        cases = [
            {"location_name": ""},
            {"address": ""},
            {"city": ""},
            {"state_code": "California"},
            {"zip_code": "1234"},
            {"location_type": "invalid"},
            {"location_fee": -1000},
            {"location_fee": 12.5},
            {"location_fee": True},
            {"location_fee": "20000"},
            {"registration_id": 2},
        ]

        for changes in cases:
            with self.subTest(changes=changes):
                with self.assertRaises(ValueError):
                    validate_location(location(**changes))

    def test_invalid_update_preserves_locations(self):
        original = location()

        save_locations(self.db, 1, [original])

        with self.assertRaises(ValueError):
            save_locations(self.db, 1, [
                location(),
                location(location_fee=-1),
            ])

        self.assertEqual(
            read_locations(self.db, 1), [original]
        )

    def test_cascade_delete(self):
        save_locations(self.db, 1, [location()])

        self.db.execute("""
            DELETE FROM registrations
            WHERE registration_id = 1
        """)

        self.assertEqual(read_locations(self.db, 1), [])


if __name__ == "__main__":
    unittest.main()
