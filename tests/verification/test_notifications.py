"""Independent tests for administrator notifications."""

import os
import unittest

from unittest.mock import patch

from backend.verification.notifications import (
    notify_admin_of_submission,
)


class VerificationNotificationTests(unittest.TestCase):

    def setUp(self):
        environment = patch.dict(
            os.environ,
            {"SVD_ADMIN_EMAIL": "admin@example.invalid"},
        )
        environment.start()
        self.addCleanup(environment.stop)

        sender = patch(
            "backend.verification.notifications.send_email"
        )
        self.sender = sender.start()
        self.addCleanup(sender.stop)

    def test_successful_notification(self):
        result = notify_admin_of_submission(1, "CA", "no")

        self.assertTrue(result)
        self.sender.assert_called_once()

        recipient, subject, body = (
            self.sender.call_args.args
        )

        self.assertEqual(recipient, "admin@example.invalid")
        self.assertIn("#1", subject)
        self.assertIn("Application ID: 1", body)
        self.assertIn("State: CA", body)
        self.assertIn("Pending review", body)

    def test_court_directory_pathway(self):
        self.assertTrue(
            notify_admin_of_submission(2, "CA", "yes")
        )

        body = self.sender.call_args.args[2]

        self.assertIn(
            "Official court directory verification",
            body,
        )

    def test_manual_credential_pathway(self):
        self.assertTrue(
            notify_admin_of_submission(3, "CA", "no")
        )

        body = self.sender.call_args.args[2]

        self.assertIn("Manual credential review", body)

    def test_unsure_pathway(self):
        self.assertTrue(
            notify_admin_of_submission(4, "CA", "unsure")
        )

        body = self.sender.call_args.args[2]

        self.assertIn("Court directory assistance", body)

    def test_missing_administrator_email(self):
        with patch.dict(os.environ, {"SVD_ADMIN_EMAIL": ""}):
            with self.assertLogs(
                "backend.verification.notifications",
                level="WARNING",
            ):
                result = notify_admin_of_submission(
                    1, "CA", "no"
                )

        self.assertFalse(result)
        self.sender.assert_not_called()

    def test_smtp_failure_is_handled(self):
        self.sender.side_effect = RuntimeError(
            "Simulated SMTP failure"
        )

        with self.assertLogs(
            "backend.verification.notifications",
            level="ERROR",
        ):
            result = notify_admin_of_submission(
                1, "CA", "no"
            )

        self.assertFalse(result)

    def test_no_confidential_attachments(self):
        notify_admin_of_submission(1, "CA", "no")

        self.assertEqual(
            len(self.sender.call_args.args),
            3,
        )
        self.assertEqual(
            self.sender.call_args.kwargs,
            {},
        )

    def test_administrator_email_trimmed(self):
        with patch.dict(os.environ, {
            "SVD_ADMIN_EMAIL": " admin@example.invalid "
        }):
            self.assertTrue(
                notify_admin_of_submission(1, "CA", "no")
            )

        self.assertEqual(
            self.sender.call_args.args[0],
            "admin@example.invalid",
        )

    def test_unknown_pathway(self):
        self.assertTrue(
            notify_admin_of_submission(5, "OR", "unknown")
        )

        body = self.sender.call_args.args[2]

        self.assertIn(
            "Individual professional review",
            body,
        )

    def test_failure_log_does_not_expose_secrets(self):
        self.sender.side_effect = RuntimeError(
            "confidential-smtp-password"
        )

        with self.assertLogs(
            "backend.verification.notifications",
            level="ERROR",
        ) as logs:
            notify_admin_of_submission(1, "CA", "no")

        self.assertNotIn(
            "confidential-smtp-password",
            " ".join(logs.output),
        )


if __name__ == "__main__":
    unittest.main()
