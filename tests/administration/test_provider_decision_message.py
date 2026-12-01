"""Verify that providers receive only their own decision messages."""

import sqlite3
import tempfile
import unittest

from contextlib import closing
from pathlib import Path

from backend.verification.applications import get_application


class ProviderDecisionMessageTests(unittest.TestCase):

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)

        self.database = Path(directory.name) / "test.db"

        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("""
                CREATE TABLE provider_verifications (
                    account_email TEXT PRIMARY KEY,
                    court_listed TEXT,
                    court_directory_url TEXT,
                    state_code TEXT,
                    status TEXT,
                    submitted_at TEXT,
                    approved_at TEXT,
                    expires_at TEXT,
                    review_notes TEXT,
                    reviewed_by TEXT
                )
            """)

            db.execute("""
                INSERT INTO provider_verifications (
                    account_email,
                    court_listed,
                    state_code,
                    status,
                    review_notes,
                    reviewed_by
                )
                VALUES (?, ?, ?, ?, ?, ?)
            """, (
                "provider@example.invalid",
                "no",
                "CA",
                "additional_information_required",
                "Please upload your current training certificate.",
                "admin@example.invalid",
            ))

    def read(self):
        return get_application(
            "provider@example.invalid",
            self.database,
        )

    def set_status(self, status):
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("""
                UPDATE provider_verifications
                SET status = ?
            """, (status,))

    def test_additional_information_message(self):
        self.assertEqual(
            self.read()["decision_message"],
            "Please upload your current training certificate.",
        )

    def test_rejection_message(self):
        self.set_status("rejected")
        self.assertIsNotNone(self.read()["decision_message"])

    def test_internal_notes_not_exposed(self):
        for status in (
            "draft",
            "pending",
            "approved",
            "revoked",
        ):
            with self.subTest(status=status):
                self.set_status(status)
                self.assertIsNone(
                    self.read()["decision_message"]
                )

    def test_administrator_identity_not_exposed(self):
        application = self.read()

        self.assertNotIn("reviewed_by", application)
        self.assertNotIn("review_notes", application)
        self.assertNotIn("account_email", application)

    def test_other_account_cannot_read_message(self):
        self.assertIsNone(
            get_application(
                "other@example.invalid",
                self.database,
            )
        )


if __name__ == "__main__":
    unittest.main()
