"""Independent tests for public provider cleanup."""

import sqlite3
import unittest

from pathlib import Path

from backend.publication.clear_providers import (
    PROVIDER_TABLES,
    clear_public_providers,
)


SCHEMA = (
    Path(__file__).resolve().parents[2]
    / "backend"
    / "database"
    / "schema.sql"
)


class ClearPublicProvidersTests(unittest.TestCase):

    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)

        self.db.execute("PRAGMA foreign_keys = ON")
        self.db.executescript(SCHEMA.read_text())

        self.db.execute("""
            CREATE TABLE geographic_test (
                zip_code TEXT PRIMARY KEY,
                city TEXT NOT NULL
            )
        """)

        with self.db:
            self.db.execute("""
                INSERT INTO geographic_test
                VALUES ('94506', 'Danville')
            """)

            self.db.executemany("""
                INSERT INTO supervisors (
                    supervisor_id, name, phone
                )
                VALUES (?, ?, ?)
            """, [
                (1, "Acquired Provider", "9255550100"),
                (-1, "Registered Provider", "9255550101"),
            ])

            self.db.executemany("""
                INSERT INTO supervisor_courts (
                    supervisor_id, state_code, county
                )
                VALUES (?, 'CA', 'Contra Costa')
            """, [(1,), (-1,)])

            self.db.execute("""
                INSERT INTO supervisor_sources (
                    source_system, source_id, supervisor_id
                )
                VALUES ('court_acquisition', 1, 1)
            """)

            self.db.executemany("""
                INSERT INTO supervisor_locations (
                    supervisor_id, location_name, address,
                    city, state_code, zip_code,
                    location_type, location_fee
                )
                VALUES (
                    ?, 'Example Library', '100 Main Street',
                    'Danville', 'CA', '94506',
                    'indoor', 0
                )
            """, [(1,), (-1,)])

    def count(self, table):
        return self.db.execute(
            f"SELECT COUNT(*) FROM {table}"
        ).fetchone()[0]

    def snapshot(self):
        return {
            table: self.db.execute(
                f"SELECT * FROM {table} ORDER BY rowid"
            ).fetchall()
            for table in (
                *PROVIDER_TABLES,
                "geographic_test",
            )
        }

    def clear(self):
        self.db.execute("BEGIN IMMEDIATE")
        return clear_public_providers(self.db)

    def test_all_provider_records_removed(self):
        self.clear()

        for table in PROVIDER_TABLES:
            with self.subTest(table=table):
                self.assertEqual(self.count(table), 0)

    def test_accurate_deletion_counts(self):
        self.assertEqual(self.clear(), {
            "supervisor_locations": 2,
            "supervisor_courts": 2,
            "supervisor_sources": 1,
            "supervisors": 2,
        })

    def test_acquired_provider_removed(self):
        self.clear()

        self.assertIsNone(self.db.execute("""
            SELECT *
            FROM supervisors
            WHERE supervisor_id = 1
        """).fetchone())

    def test_registered_provider_removed(self):
        self.clear()

        self.assertIsNone(self.db.execute("""
            SELECT *
            FROM supervisors
            WHERE supervisor_id = -1
        """).fetchone())

    def test_geographic_data_preserved(self):
        before = self.snapshot()["geographic_test"]

        self.clear()

        self.assertEqual(
            self.snapshot()["geographic_test"],
            before,
        )

    def test_foreign_key_integrity(self):
        self.clear()

        self.assertEqual(
            self.db.execute(
                "PRAGMA foreign_key_check"
            ).fetchall(),
            [],
        )

    def test_database_integrity(self):
        self.clear()
        self.db.commit()

        self.assertEqual(
            self.db.execute(
                "PRAGMA integrity_check"
            ).fetchone()[0],
            "ok",
        )

    def test_transaction_required(self):
        before = self.snapshot()

        with self.assertRaisesRegex(
            ValueError,
            "requires an active transaction",
        ):
            clear_public_providers(self.db)

        self.assertEqual(self.snapshot(), before)

    def test_foreign_key_enforcement_required(self):
        before = self.snapshot()

        self.db.execute("PRAGMA foreign_keys = OFF")
        self.db.execute("BEGIN IMMEDIATE")

        with self.assertRaisesRegex(
            ValueError,
            "requires foreign key enforcement",
        ):
            clear_public_providers(self.db)

        self.assertEqual(self.snapshot(), before)

    def test_transaction_rollback(self):
        before = self.snapshot()

        self.clear()
        self.db.rollback()

        self.assertEqual(self.snapshot(), before)

    def test_transaction_remains_open(self):
        self.clear()

        self.assertTrue(self.db.in_transaction)

    def test_repeated_cleanup(self):
        self.clear()

        self.assertEqual(
            clear_public_providers(self.db),
            dict.fromkeys(PROVIDER_TABLES, 0),
        )

    def test_empty_directory_cleanup(self):
        self.clear()
        self.db.commit()

        self.assertEqual(
            self.clear(),
            dict.fromkeys(PROVIDER_TABLES, 0),
        )

    def test_cleanup_failure_can_be_rolled_back(self):
        before = self.snapshot()

        self.db.execute("""
            CREATE TRIGGER block_provider_deletion
            BEFORE DELETE ON supervisors
            BEGIN
                SELECT RAISE(
                    ABORT,
                    'Simulated provider cleanup failure'
                );
            END
        """)

        self.db.execute("BEGIN IMMEDIATE")

        with self.assertRaisesRegex(
            sqlite3.IntegrityError,
            "Simulated provider cleanup failure",
        ):
            clear_public_providers(self.db)

        self.db.rollback()

        self.assertEqual(self.snapshot(), before)

    def test_schema_preserved(self):
        before = self.db.execute("""
            SELECT type, name, sql
            FROM sqlite_master
            ORDER BY type, name
        """).fetchall()

        self.clear()

        after = self.db.execute("""
            SELECT type, name, sql
            FROM sqlite_master
            ORDER BY type, name
        """).fetchall()

        self.assertEqual(after, before)


if __name__ == "__main__":
    unittest.main()
