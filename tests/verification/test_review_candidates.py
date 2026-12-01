"""Tests for private administrative acquisition candidate lookup."""

import unittest

from pathlib import Path
from unittest.mock import patch

from backend.verification.review_candidates import (
    get_review_candidates,
)


MODULE = "backend.verification.review_candidates"


class ReviewCandidatesTests(unittest.TestCase):

    def setUp(self):
        self.database = Path("/unused/registration.db")
        self.source = Path("/unused/registry.db")

        self.application = {
            "verification_id": 1,
            "status": "pending",
            "court_listed": "yes",
            "state_code": "CA",
        }

        self.profile = {
            "first_name": "Example",
            "last_name": "Provider",
            "account_email": "provider@example.invalid",
            "email_verified_at": "2026-11-30 12:00:00",
            "state_code": "CA",
            "status": "hidden",
        }

        self.details = {
            "application": self.application,
            "profile": self.profile,
        }

        self.candidates = [
            {
                "supervisor_id": 10,
                "name": "Example Provider",
                "state_code": "CA",
                "matching_evidence": [
                    "verified_account_email",
                ],
            },
        ]

        details_patch = patch(
            f"{MODULE}.get_review_details",
            return_value=self.details,
        )

        matching_patch = patch(
            f"{MODULE}.find_acquisition_candidates",
            return_value=self.candidates,
        )

        self.get_details = details_patch.start()
        self.find = matching_patch.start()

        self.addCleanup(details_patch.stop)
        self.addCleanup(matching_patch.stop)

    def lookup(self):
        return get_review_candidates(
            1,
            database_path=self.database,
            source_path=self.source,
        )

    def test_successful_candidate_lookup(self):
        result = self.lookup()

        self.assertEqual(result["verification_id"], 1)
        self.assertEqual(result["candidate_count"], 1)
        self.assertEqual(result["candidates"], self.candidates)

    def test_registration_database_forwarded(self):
        self.lookup()

        self.get_details.assert_called_once_with(
            1,
            database_path=self.database,
        )

    def test_acquisition_database_forwarded(self):
        self.lookup()

        self.find.assert_called_once_with(
            self.profile,
            source_path=self.source,
        )

    def test_candidates_remain_unverified(self):
        result = self.lookup()

        self.assertEqual(
            result["status"],
            "unverified_candidates",
        )

        self.assertNotIn("approved_at", result)
        self.assertNotIn("verification_method", result)

    def test_no_candidates(self):
        self.find.return_value = []

        result = self.lookup()

        self.assertEqual(result["candidate_count"], 0)
        self.assertEqual(result["candidates"], [])

    def test_multiple_candidates_preserved(self):
        self.find.return_value = [
            {"supervisor_id": 10},
            {"supervisor_id": 20},
        ]

        result = self.lookup()

        self.assertEqual(result["candidate_count"], 2)

        self.assertEqual(
            result["candidates"],
            self.find.return_value,
        )

    def test_unknown_application_rejected(self):
        self.get_details.return_value = None

        with self.assertRaisesRegex(
            ValueError,
            "application not found",
        ):
            self.lookup()

        self.find.assert_not_called()

    def test_nonpending_applications_rejected(self):
        for status in (
            "draft",
            "approved",
            "additional_information_required",
            "rejected",
            "revoked",
        ):
            with self.subTest(status=status):
                self.application["status"] = status

                with self.assertRaisesRegex(
                    ValueError,
                    "must be pending review",
                ):
                    self.lookup()

        self.find.assert_not_called()

    def test_manual_credential_path_rejected(self):
        self.application["court_listed"] = "no"

        with self.assertRaisesRegex(
            ValueError,
            "not using court directory review",
        ):
            self.lookup()

        self.find.assert_not_called()

    def test_unsure_path_supported(self):
        self.application["court_listed"] = "unsure"

        result = self.lookup()

        self.assertEqual(result["candidate_count"], 1)

    def test_missing_profile_rejected(self):
        self.details["profile"] = None

        with self.assertRaisesRegex(
            ValueError,
            "Provider profile not found",
        ):
            self.lookup()

        self.find.assert_not_called()

    def test_deleted_profile_rejected(self):
        self.profile["status"] = "deleted"

        with self.assertRaisesRegex(
            ValueError,
            "Provider profile not found",
        ):
            self.lookup()

        self.find.assert_not_called()

    def test_state_mismatch_rejected(self):
        self.profile["state_code"] = "NV"

        with self.assertRaisesRegex(
            ValueError,
            "states do not match",
        ):
            self.lookup()

        self.find.assert_not_called()

    def test_noncalifornia_application_supported(self):
        self.application["state_code"] = "NV"
        self.profile["state_code"] = "NV"
        self.find.return_value = []

        result = self.lookup()

        self.assertEqual(result["candidate_count"], 0)

        self.find.assert_called_once_with(
            self.profile,
            source_path=self.source,
        )

    def test_acquisition_failure_not_reported_as_empty(self):
        self.find.side_effect = RuntimeError(
            "Acquisition database unavailable."
        )

        with self.assertRaisesRegex(
            RuntimeError,
            "Acquisition database unavailable",
        ):
            self.lookup()


if __name__ == "__main__":
    unittest.main()
