import tempfile
import unittest

from contextlib import closing
from pathlib import Path

from backend.registration.database import connect
from backend.registration.database import initialize as initialize_registration
from backend.verification.database import initialize
from backend.verification.applications import (
    get_application,
    save_application,
)


class VerificationApplicationTests(unittest.TestCase):

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)

        self.path = Path(temp.name) / "registration.db"
        self.email = "provider@example.invalid"

        initialize_registration(self.path)
        initialize(self.path)

    def save(self, path="yes", state="CA", url=None):
        return save_application(
            self.email,
            path,
            state,
            url,
            database_path=self.path,
        )

    def test_new_application(self):
        self.assertIsNone(
            get_application(self.email, self.path)
        )

    def test_optional_directory_link(self):
        result = self.save()
        self.assertEqual(result["court_listed"], "yes")
        self.assertIsNone(result["court_directory_url"])
        self.assertEqual(result["status"], "draft")

    def test_save_directory_link(self):
        url = "https://court.example.invalid/providers.pdf"
        result = self.save(url=url)
        self.assertEqual(result["court_directory_url"], url)

    def test_change_path_clears_link(self):
        self.save(url="https://court.example.invalid/list")
        result = self.save(path="no")

        self.assertEqual(result["court_listed"], "no")
        self.assertIsNone(result["court_directory_url"])

    def test_unsure_path(self):
        result = self.save(path="unsure")
        self.assertEqual(result["court_listed"], "unsure")

    def test_invalid_path(self):
        with self.assertRaises(ValueError):
            self.save(path="invalid")

    def test_invalid_url(self):
        for url in (
            "not-a-url",
            "javascript:alert(1)",
            "https://",
            "https://user:password@example.invalid",
        ):
            with self.subTest(url=url):
                with self.assertRaises(ValueError):
                    self.save(url=url)

    def test_invalid_state(self):
        with self.assertRaises(ValueError):
            self.save(state="California")

    def test_account_isolation(self):
        self.save()

        self.assertIsNone(
            get_application("other@example.invalid", self.path)
        )

    def test_case_insensitive_account(self):
        self.save()

        result = get_application(
            self.email.upper(), self.path
        )

        self.assertEqual(result["court_listed"], "yes")

    def test_approved_application_protected(self):
        self.save()

        with closing(connect(self.path)) as db, db:
            db.execute("""
                UPDATE provider_verifications
                SET status = 'approved'
                WHERE account_email = ?
            """, (self.email,))

        with self.assertRaises(ValueError):
            self.save(path="no")

        self.assertEqual(
            get_application(self.email, self.path)["status"],
            "approved",
        )

    def test_unchanged_approved_application(self):
        self.save()

        with closing(connect(self.path)) as db, db:
            db.execute("""
                UPDATE provider_verifications
                SET status = 'approved'
                WHERE account_email = ?
            """, (self.email,))

        self.assertEqual(self.save()["status"], "approved")

    def test_administrative_fields_are_private(self):
        result = self.save()

        for field in (
            "reviewed_by",
            "review_notes",
            "verified_source_url",
            "verification_method",
        ):
            self.assertNotIn(field, result)


if __name__ == "__main__":
    unittest.main()
