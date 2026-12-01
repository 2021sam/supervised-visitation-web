"""Tests for provider decision notifications."""

import sqlite3
from contextlib import closing
import tempfile
import unittest

from pathlib import Path
from unittest.mock import patch

from backend.verification.decision_notification import (
    notify_saved_decision,
)


MODULE = "backend.verification.decision_notification"


class DecisionNotificationTests(unittest.TestCase):

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)

        self.database = Path(directory.name) / "test.db"

        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("""
                CREATE TABLE provider_verifications (
                    verification_id INTEGER PRIMARY KEY,
                    account_email TEXT,
                    submission_revision INTEGER,
                    status TEXT
                )
            """)

            db.execute("""
                INSERT INTO provider_verifications
                VALUES (1, 'provider@example.invalid', 1, 'approved')
            """)

        sender = patch(MODULE + ".send_email")
        self.sender = sender.start()
        self.addCleanup(sender.stop)

    def set_status(self, status):
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("""
                UPDATE provider_verifications
                SET status = ?
                WHERE verification_id = 1
            """, (status,))

    def notify(self, decision="approved", revision=1):
        return notify_saved_decision(
            1,
            revision,
            decision,
            self.database,
        )

    def test_approved(self):
        self.assertTrue(self.notify())

        recipient, subject, body = self.sender.call_args.args

        self.assertEqual(
            recipient,
            "provider@example.invalid",
        )
        self.assertIn("Approved", subject)
        self.assertIn(
            "https://supervisedvisitproviders.com/profile",
            body,
        )
        self.assertIn(
            "does not automatically publish",
            body,
        )

    def test_additional_information(self):
        self.set_status("additional_information_required")

        self.assertTrue(
            self.notify("additional_information_required")
        )

        self.assertIn(
            "Additional Information Required",
            self.sender.call_args.args[1],
        )

    def test_rejected(self):
        self.set_status("rejected")

        self.assertTrue(self.notify("rejected"))

        self.assertIn(
            "was not approved",
            self.sender.call_args.args[2],
        )

    def test_stale_revision(self):
        self.assertFalse(self.notify(revision=2))
        self.sender.assert_not_called()

    def test_changed_status(self):
        self.set_status("pending")

        self.assertFalse(self.notify())
        self.sender.assert_not_called()

    def test_invalid_decision(self):
        self.assertFalse(self.notify("pending"))
        self.sender.assert_not_called()

    def test_missing_application(self):
        self.assertFalse(
            notify_saved_decision(
                999,
                1,
                "approved",
                self.database,
            )
        )

        self.sender.assert_not_called()

    def test_email_failure(self):
        self.sender.side_effect = RuntimeError("SMTP failure")

        self.assertFalse(self.notify())

        with closing(sqlite3.connect(self.database)) as db, db:
            status = db.execute("""
                SELECT status
                FROM provider_verifications
                WHERE verification_id = 1
            """).fetchone()[0]

        self.assertEqual(status, "approved")


if __name__ == "__main__":
    unittest.main()
