import sqlite3
import tempfile
import unittest

from contextlib import closing
from pathlib import Path

from backend.registration.database import connect
from backend.registration.database import initialize as initialize_registration
from backend.verification.database import initialize


class VerificationDatabaseTests(unittest.TestCase):

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)

        self.path = Path(temp.name) / "registration.db"

        initialize_registration(self.path)
        initialize(self.path)

    def test_initialize_is_repeatable(self):
        initialize(self.path)
        initialize(self.path)

    def test_default_status_is_draft(self):
        with closing(connect(self.path)) as db, db:
            db.execute("""
                INSERT INTO provider_verifications (
                    account_email, court_listed, state_code
                )
                VALUES (?, ?, ?)
            """, ("provider@example.invalid", "yes", "CA"))

            row = db.execute("""
                SELECT status, approved_at
                FROM provider_verifications
            """).fetchone()

            self.assertEqual(row["status"], "draft")
            self.assertIsNone(row["approved_at"])

    def test_invalid_path_rejected(self):
        with closing(connect(self.path)) as db, db:
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("""
                    INSERT INTO provider_verifications (
                        account_email, court_listed, state_code
                    )
                    VALUES (?, ?, ?)
                """, ("provider@example.invalid", "invalid", "CA"))

    def test_unique_account(self):
        with closing(connect(self.path)) as db, db:
            sql = """
                INSERT INTO provider_verifications (
                    account_email, court_listed, state_code
                )
                VALUES (?, ?, ?)
            """

            db.execute(
                sql, ("provider@example.invalid", "yes", "CA")
            )

            with self.assertRaises(sqlite3.IntegrityError):
                db.execute(
                    sql, ("PROVIDER@example.invalid", "no", "CA")
                )

    def test_nationwide_state_support(self):
        with closing(connect(self.path)) as db, db:
            for state in ("CA", "NY", "TX", "OR", "FL"):
                db.execute("""
                    INSERT INTO provider_verifications (
                        account_email, court_listed, state_code
                    )
                    VALUES (?, ?, ?)
                """, (f"{state}@example.invalid", "unsure", state))

            count = db.execute("""
                SELECT COUNT(*) FROM provider_verifications
            """).fetchone()[0]

            self.assertEqual(count, 5)


if __name__ == "__main__":
    unittest.main()
