import sqlite3
import tempfile
import unittest

from pathlib import Path
from unittest.mock import patch

from backend.main import app, lifespan
from backend.registration.database import initialize


class ApplicationStartupTests(unittest.IsolatedAsyncioTestCase):

    async def test_application_initializes_registration_database(self):
        with patch(
            "backend.main.initialize_registration_database"
        ) as initialize_database:

            async with lifespan(app):
                initialize_database.assert_called_once_with()

    def test_initializer_creates_verification_schema(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "registration.db"

            initialize(path)

            with sqlite3.connect(path) as db:
                tables = {
                    row[0]
                    for row in db.execute("""
                        SELECT name
                        FROM sqlite_master
                        WHERE type = 'table'
                    """)
                }

                required = {
                    "registrations",
                    "registration_rates",
                    "registration_locations",
                    "provider_verifications",
                    "verification_identity_checks",
                    "verification_court_evidence",
                    "verification_qualification_checks",
                }

                self.assertTrue(required.issubset(tables))

                columns = {
                    row[1]
                    for row in db.execute(
                        "PRAGMA table_info(provider_verifications)"
                    )
                }

                self.assertIn("submission_revision", columns)

    def test_reinitialization_preserves_registration(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "registration.db"

            initialize(path)

            with sqlite3.connect(path) as db:
                db.execute("""
                    INSERT INTO registrations (
                        account_email,
                        status
                    )
                    VALUES ('provider@example.com', 'hidden')
                """)

            initialize(path)

            with sqlite3.connect(path) as db:
                count = db.execute("""
                    SELECT COUNT(*)
                    FROM registrations
                    WHERE account_email = 'provider@example.com'
                """).fetchone()[0]

                self.assertEqual(count, 1)


if __name__ == "__main__":
    unittest.main()
