"""Tests for server-controlled administrator eligibility."""

import os
import unittest

from unittest.mock import patch

from backend.administration.allowlist import (
    normalize_email,
    administrator_emails,
    is_administrator,
)


class AdministratorAllowlistTests(unittest.TestCase):

    def setUp(self):
        environment = patch.dict(
            os.environ,
            {
                "SVD_ADMIN_EMAILS": "admin@example.invalid",
                "SVD_ADMIN_EMAIL": "notifications@example.invalid",
            },
        )

        environment.start()
        self.addCleanup(environment.stop)

    def test_authorized_administrator(self):
        self.assertTrue(
            is_administrator("admin@example.invalid")
        )

    def test_ordinary_provider_denied(self):
        self.assertFalse(
            is_administrator("provider@example.invalid")
        )

    def test_notification_recipient_not_automatically_authorized(self):
        self.assertFalse(
            is_administrator("notifications@example.invalid")
        )

    def test_case_insensitive_email(self):
        self.assertTrue(
            is_administrator("ADMIN@EXAMPLE.INVALID")
        )

    def test_email_whitespace(self):
        self.assertTrue(
            is_administrator(" admin@example.invalid ")
        )

    def test_multiple_administrators(self):
        with patch.dict(os.environ, {
            "SVD_ADMIN_EMAILS": (
                "first@example.invalid,"
                " SECOND@example.invalid "
            )
        }):
            self.assertTrue(
                is_administrator("first@example.invalid")
            )
            self.assertTrue(
                is_administrator("second@example.invalid")
            )
            self.assertFalse(
                is_administrator("admin@example.invalid")
            )

    def test_missing_configuration_denies_access(self):
        os.environ.pop("SVD_ADMIN_EMAILS", None)

        self.assertEqual(
            administrator_emails(),
            frozenset(),
        )

        self.assertFalse(
            is_administrator("admin@example.invalid")
        )

    def test_empty_configuration_denies_access(self):
        with patch.dict(os.environ, {
            "SVD_ADMIN_EMAILS": " , , "
        }):
            self.assertFalse(
                is_administrator("admin@example.invalid")
            )

    def test_partial_email_match_denied(self):
        self.assertFalse(
            is_administrator("fakeadmin@example.invalid")
        )

        self.assertFalse(
            is_administrator("admin@example.invalid.evil.com")
        )

    def test_invalid_email_values(self):
        for value in (None, "", 123, [], {}):
            with self.subTest(value=value):
                self.assertFalse(is_administrator(value))

    def test_duplicate_administrators_removed(self):
        with patch.dict(os.environ, {
            "SVD_ADMIN_EMAILS": (
                "admin@example.invalid,"
                "ADMIN@example.invalid"
            )
        }):
            self.assertEqual(
                administrator_emails(),
                frozenset({"admin@example.invalid"}),
            )

    def test_normalize_email(self):
        self.assertEqual(
            normalize_email(" ADMIN@EXAMPLE.INVALID "),
            "admin@example.invalid",
        )


if __name__ == "__main__":
    unittest.main()
