"""Tests for professional identity protection."""

import tempfile
import unittest

from contextlib import closing
from pathlib import Path

from backend.registration.database import connect, initialize
from backend.registration.profiles import get_profile, save_profile
from backend.verification.applications import save_application
from backend.verification.profile_protection import (
    ProtectedProfileError,
)


class ProfileProtectionTests(unittest.TestCase):

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)

        self.path = Path(temp.name) / "registration.db"
        self.email = "provider@example.invalid"

        initialize(self.path)

        self.original = {
            "first_name": "Original",
            "middle_name": "Middle",
            "last_name": "Provider",
            "provider_type": "individual",
            "business_name": "Original Business",
            "state_code": "CA",
            "phone": "9255550100",
            "email": self.email,
        }

        self.save(self.original)

    def save(self, values, email=None):
        return save_profile(
            email or self.email,
            values,
            database_path=self.path,
        )

    def profile(self):
        return get_profile(
            self.email,
            database_path=self.path,
        )

    def set_status(self, status):
        save_application(
            self.email,
            "yes",
            "CA",
            database_path=self.path,
        )

        with closing(connect(self.path)) as db, db:
            db.execute("""
                UPDATE provider_verifications
                SET status = ?
                WHERE account_email = ?
            """, (status, self.email))

    def test_no_application_allows_identity_changes(self):
        self.save({"first_name": "Updated"})

        self.assertEqual(
            self.profile()["first_name"],
            "Updated",
        )

    def test_draft_allows_identity_changes(self):
        self.set_status("draft")

        self.save({"first_name": "Updated"})

        self.assertEqual(
            self.profile()["first_name"],
            "Updated",
        )

    def test_pending_allows_identity_changes(self):
        self.set_status("pending")

        changes = {
            "first_name": "Different",
            "middle_name": "Different",
            "last_name": "DifferentLast",
            "provider_type": "agency",
            "business_name": "Different Business",
            "state_code": "OR",
            "phone": "9255550199",
            "email": "different@example.invalid",
        }

        for field, value in changes.items():
            with self.subTest(field=field):
                self.save({field: value})

                self.assertEqual(
                    self.profile()[field],
                    value,
                )

    def test_identical_first_and_last_names_rejected(self):
        for last_name in ("Mary", "MARY", " mary "):
            with self.subTest(last_name=last_name):
                with self.assertRaisesRegex(
                    ValueError,
                    "First name and last name must be different.",
                ):
                    self.save({
                        "first_name": "Mary",
                        "last_name": last_name,
                    })

        self.assertEqual(self.profile()["first_name"], "Original")
        self.assertEqual(self.profile()["last_name"], "Provider")

    def test_approved_protects_identity(self):
        self.set_status("approved")

        with self.assertRaises(ProtectedProfileError):
            self.save({"last_name": "Different"})

    def test_additional_information_allows_identity(self):
        self.set_status("additional_information_required")

        self.save({"first_name": "Different"})
        self.assertEqual(self.profile()["first_name"], "Different")

    def test_unchanged_identity_allowed(self):
        self.set_status("approved")

        self.save(self.original)

        for field, value in self.original.items():
            self.assertEqual(
                self.profile()[field],
                value,
            )

    def test_approved_allows_business_information(self):
        self.set_status("approved")

        self.save({
            "additional_info": "Updated service information.",
        })

        self.assertEqual(
            self.profile()["additional_info"],
            "Updated service information.",
        )

    def test_approved_allows_travel_rates(self):
        self.set_status("approved")

        self.save({
            "price_per_mile": 125,
            "driving_hourly_rate": 5000,
        })

        profile = self.profile()

        self.assertEqual(profile["price_per_mile"], 125)
        self.assertEqual(profile["driving_hourly_rate"], 5000)

    def test_cannot_clear_protected_identity(self):
        self.set_status("approved")

        with self.assertRaises(ProtectedProfileError):
            self.save({"first_name": None})

        self.assertEqual(
            self.profile()["first_name"],
            "Original",
        )

    def test_rejected_update_preserves_business_information(self):
        self.set_status("approved")

        self.save({"additional_info": "Original information"})

        with self.assertRaises(ProtectedProfileError):
            self.save({
                "first_name": "Different",
                "additional_info": "Changed information",
            })

        profile = self.profile()

        self.assertEqual(profile["first_name"], "Original")
        self.assertEqual(
            profile["additional_info"],
            "Original information",
        )

    def test_other_account_not_restricted(self):
        self.set_status("approved")

        other = "other@example.invalid"

        self.save({"first_name": "Other"}, email=other)
        self.save({"first_name": "Updated"}, email=other)

        profile = get_profile(
            other,
            database_path=self.path,
        )

        self.assertEqual(profile["first_name"], "Updated")
        self.assertEqual(
            self.profile()["first_name"],
            "Original",
        )


if __name__ == "__main__":
    unittest.main()
