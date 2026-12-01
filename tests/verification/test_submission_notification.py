"""Tests for notifications using saved verification applications."""

import tempfile
import unittest

from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from backend.registration.database import connect, initialize
from backend.verification.applications import save_application
from backend.verification.submission_notification import (
    notify_saved_submission,
)


class SubmissionNotificationTests(unittest.TestCase):

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)

        self.path = Path(temp.name) / "registration.db"
        self.email = "provider@example.invalid"

        initialize(self.path)

        notification = patch(
            "backend.verification.submission_notification."
            "notify_admin_of_submission"
        )

        self.notification = notification.start()
        self.notification.return_value = True
        self.addCleanup(notification.stop)

    def create_application(
        self,
        status="pending",
        pathway="no",
    ):
        save_application(
            self.email,
            pathway,
            "CA",
            database_path=self.path,
        )

        with closing(connect(self.path)) as db, db:
            db.execute("""
                UPDATE provider_verifications
                SET status = ?
                WHERE account_email = ?
            """, (status, self.email))

            row = db.execute("""
                SELECT verification_id
                FROM provider_verifications
                WHERE account_email = ?
            """, (self.email,)).fetchone()

        return row["verification_id"]

    def test_pending_application_notifies_admin(self):
        verification_id = self.create_application()

        result = notify_saved_submission(
            self.email,
            self.path,
        )

        self.assertTrue(result)
        self.notification.assert_called_once_with(
            verification_id,
            "CA",
            "no",
        )

    def test_missing_application(self):
        self.assertFalse(
            notify_saved_submission(self.email, self.path)
        )

        self.notification.assert_not_called()

    def test_draft_application(self):
        self.create_application(status="draft")

        self.assertFalse(
            notify_saved_submission(self.email, self.path)
        )

        self.notification.assert_not_called()

    def test_approved_application(self):
        self.create_application(status="approved")

        self.assertFalse(
            notify_saved_submission(self.email, self.path)
        )

        self.notification.assert_not_called()

    def test_rejected_application(self):
        self.create_application(status="rejected")

        self.assertFalse(
            notify_saved_submission(self.email, self.path)
        )

        self.notification.assert_not_called()

    def test_account_isolation(self):
        self.create_application()

        self.assertFalse(
            notify_saved_submission(
                "other@example.invalid",
                self.path,
            )
        )

        self.notification.assert_not_called()

    def test_email_normalization(self):
        verification_id = self.create_application()

        self.assertTrue(
            notify_saved_submission(
                " PROVIDER@EXAMPLE.INVALID ",
                self.path,
            )
        )

        self.notification.assert_called_once_with(
            verification_id,
            "CA",
            "no",
        )

    def test_delivery_failure(self):
        self.create_application()
        self.notification.return_value = False

        self.assertFalse(
            notify_saved_submission(self.email, self.path)
        )

        with closing(connect(self.path)) as db:
            row = db.execute("""
                SELECT status
                FROM provider_verifications
                WHERE account_email = ?
            """, (self.email,)).fetchone()

        self.assertEqual(row["status"], "pending")

    def test_database_failure(self):
        with patch(
            "backend.verification.submission_notification.connect",
            side_effect=RuntimeError("Database unavailable"),
        ):
            with self.assertLogs(
                "backend.verification.submission_notification",
                level="ERROR",
            ):
                result = notify_saved_submission(
                    self.email,
                    self.path,
                )

        self.assertFalse(result)
        self.notification.assert_not_called()


if __name__ == "__main__":
    unittest.main()
