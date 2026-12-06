"""Test secure inquiry email delivery."""

import tempfile
import time
import unittest

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from backend.inquiry.database import initialize, connect
from backend.inquiry.forms import save_inquiry
from backend.inquiry.submissions import create_submission
from backend.inquiry.notifications import notify_supervisor


class NotificationTests(unittest.TestCase):

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)

        self.database = Path(temp.name) / "inquiry.db"
        initialize(self.database)

        self.email = "client@example.com"
        self.recipient = {
            "registration_id": 1,
            "account_email": "supervisor@example.com",
        }

        for module in ("submissions", "notifications"):
            mock = patch(
                f"backend.inquiry.{module}.resolve_recipient",
                return_value=self.recipient,
            )
            mock.start()
            self.addCleanup(mock.stop)

        save_inquiry(
            self.email,
            {"requester_name": "Test Client"},
            self.database,
        )

        self.submission = create_submission(
            self.email, -1, True, self.database
        )

    def notify(self):
        return notify_supervisor(
            self.submission,
            self.email,
            self.database,
        )

    @patch("backend.inquiry.notifications.send_email")
    def test_concurrent_delivery(self, sender):
        sender.side_effect = lambda *a, **k: time.sleep(0.1)

        with ThreadPoolExecutor(max_workers=5) as pool:
            results = list(
                pool.map(lambda _: self.notify(), range(5))
            )

        self.assertTrue(all(results))
        sender.assert_called_once()

    @patch("backend.inquiry.notifications.send_email")
    def test_failed_delivery_retry(self, sender):
        sender.side_effect = RuntimeError("SMTP failure")

        with self.assertRaises(RuntimeError):
            self.notify()

        sender.side_effect = None

        self.assertTrue(self.notify())
        self.assertTrue(self.notify())
        self.assertEqual(sender.call_count, 2)

        with closing(connect(self.database)) as db:
            row = db.execute("""
                SELECT notified_at
                FROM inquiry_submissions
                WHERE submission_id = ?
            """, (self.submission,)).fetchone()

        self.assertIsNotNone(row["notified_at"])

    @patch("backend.inquiry.notifications.send_email")
    def test_unauthorized_delivery(self, sender):
        with self.assertRaises(ValueError):
            notify_supervisor(
                self.submission,
                "unauthorized@example.com",
                self.database,
            )

        sender.assert_not_called()

    @patch("backend.inquiry.notifications.send_email")
    def test_changed_recipient(self, sender):
        self.recipient["account_email"] = "changed@example.com"

        with self.assertRaises(ValueError):
            self.notify()

        sender.assert_not_called()

    @patch("backend.inquiry.notifications.send_email")
    def test_email_content(self, sender):
        self.assertTrue(self.notify())

        destination, subject, body = sender.call_args.args

        self.assertEqual(
            destination, self.recipient["account_email"]
        )
        self.assertIn(self.email, body)
        self.assertIn("Test Client", body)


if __name__ == "__main__":
    unittest.main()
