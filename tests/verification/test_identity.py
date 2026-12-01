"""Tests for private administrative identity verification."""

import tempfile
import unittest

from pathlib import Path
from contextlib import closing

from backend.registration.database import (
    initialize,
    connect,
)

from backend.verification.identity import (
    record_identity_check,
    list_identity_checks,
    latest_identity_check,
)


EMAIL = "provider@example.invalid"


class IdentityVerificationTests(unittest.TestCase):

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)

        self.database = Path(temp.name) / "registration.db"

        initialize(self.database)

        with closing(connect(self.database)) as db, db:
            db.execute("""
                INSERT INTO registrations (
                    account_email,
                    first_name,
                    last_name,
                    provider_type,
                    state_code,
                    email_verified_at
                )
                VALUES (
                    ?, 'Example', 'Provider',
                    'individual', 'CA',
                    CURRENT_TIMESTAMP
                )
            """, (EMAIL,))

            cursor = db.execute("""
                INSERT INTO provider_verifications (
                    account_email,
                    court_listed,
                    state_code,
                    status,
                    submission_revision
                )
                VALUES (?, 'yes', 'CA', 'pending', 1)
            """, (EMAIL,))

            self.verification_id = cursor.lastrowid

        self.defaults = {
            "expected_submission_revision": 1,
            "status": "verified",
            "reviewed_by": "administrator",
            "review_notes": "Live video identity review completed.",
            "verified_first_name": "Example",
            "verified_last_name": "Provider",
            "database_path": self.database,
        }

    def record(self, **overrides):
        return record_identity_check(
            self.verification_id,
            **{**self.defaults, **overrides},
        )

    def history(self):
        return list_identity_checks(
            self.verification_id,
            self.database,
        )

    def latest(self):
        return latest_identity_check(
            self.verification_id,
            self.database,
        )

    def update_application(self, **values):
        allowed = {
            "status",
            "state_code",
            "court_listed",
        }

        assert set(values) <= allowed

        assignments = ", ".join(
            f"{key} = ?" for key in values
        )

        with closing(connect(self.database)) as db, db:
            db.execute(
                f"""
                UPDATE provider_verifications
                SET {assignments}
                WHERE verification_id = ?
                """,
                (*values.values(), self.verification_id),
            )

    def update_profile(self, **values):
        allowed = {
            "first_name",
            "middle_name",
            "last_name",
            "provider_type",
            "business_name",
            "state_code",
            "status",
        }

        assert set(values) <= allowed

        assignments = ", ".join(
            f"{key} = ?" for key in values
        )

        with closing(connect(self.database)) as db, db:
            db.execute(
                f"""
                UPDATE registrations
                SET {assignments}
                WHERE account_email = ?
                """,
                (*values.values(), EMAIL),
            )

    def test_successful_identity_verification(self):
        result = self.record()

        self.assertEqual(result["status"], "verified")
        self.assertEqual(result["method"], "manual_video")
        self.assertEqual(result["verified_first_name"], "Example")
        self.assertEqual(result["verified_last_name"], "Provider")
        self.assertEqual(result["reviewed_by"], "administrator")
        self.assertTrue(result["checked_at"])
        self.assertIsNone(result["external_reference"])

        self.assertEqual(len(self.history()), 1)

    def test_empty_identity_history(self):
        self.assertEqual(self.history(), [])
        self.assertIsNone(self.latest())

    def test_normalized_personal_name(self):
        result = self.record(
            verified_first_name="  EXAMPLE  ",
            verified_last_name="  PROVIDER  ",
        )

        self.assertEqual(result["status"], "verified")

    def test_matching_middle_name(self):
        self.update_profile(middle_name="Middle")

        result = self.record(
            verified_middle_name="Middle",
        )

        self.assertEqual(result["status"], "verified")

    def test_missing_middle_name_rejected(self):
        self.update_profile(middle_name="Middle")

        with self.assertRaisesRegex(
            ValueError,
            "does not match provider identity",
        ):
            self.record()

        self.assertEqual(self.history(), [])

    def test_mismatched_middle_name_rejected(self):
        self.update_profile(middle_name="Middle")

        with self.assertRaisesRegex(
            ValueError,
            "does not match provider identity",
        ):
            self.record(
                verified_middle_name="Different",
            )

    def test_mismatched_first_name_rejected(self):
        with self.assertRaisesRegex(
            ValueError,
            "does not match provider identity",
        ):
            self.record(
                verified_first_name="Different",
            )

    def test_mismatched_last_name_rejected(self):
        with self.assertRaisesRegex(
            ValueError,
            "does not match provider identity",
        ):
            self.record(
                verified_last_name="Different",
            )

    def test_missing_verified_name_rejected(self):
        for field in (
            "verified_first_name",
            "verified_last_name",
        ):
            with self.subTest(field=field):
                with self.assertRaisesRegex(
                    ValueError,
                    "first and last names are required",
                ):
                    self.record(**{field: None})

        self.assertEqual(self.history(), [])

    def test_invalid_name_type_rejected(self):
        with self.assertRaisesRegex(
            ValueError,
            "Invalid verified name",
        ):
            self.record(verified_first_name=123)

    def test_agency_personal_identity_supported(self):
        self.update_profile(
            provider_type="agency",
            business_name="Example Agency",
        )

        result = self.record()

        self.assertEqual(result["status"], "verified")

    def test_agency_business_name_not_personal_identity(self):
        self.update_profile(
            provider_type="agency",
            business_name="Example Agency",
        )

        with self.assertRaisesRegex(
            ValueError,
            "does not match provider identity",
        ):
            self.record(
                verified_first_name="Example",
                verified_last_name="Agency",
            )

    def test_failed_identity_check(self):
        result = self.record(
            status="failed",
            review_notes="Identity could not be confirmed.",
        )

        self.assertEqual(result["status"], "failed")
        self.assertIsNone(result["verified_first_name"])
        self.assertIsNone(result["verified_middle_name"])
        self.assertIsNone(result["verified_last_name"])

    def test_inconclusive_identity_check(self):
        result = self.record(
            status="inconclusive",
            review_notes="Additional identity review required.",
        )

        self.assertEqual(result["status"], "inconclusive")
        self.assertIsNone(result["verified_first_name"])
        self.assertIsNone(result["verified_last_name"])

    def test_invalid_status_rejected(self):
        with self.assertRaisesRegex(
            ValueError,
            "Invalid identity verification status",
        ):
            self.record(status="unsupported")

    def test_reviewer_required(self):
        with self.assertRaisesRegex(
            ValueError,
            "Reviewer is required",
        ):
            self.record(reviewed_by=" ")

    def test_review_notes_required(self):
        with self.assertRaisesRegex(
            ValueError,
            "Review notes are required",
        ):
            self.record(review_notes=" ")

    def test_unknown_application_rejected(self):
        with self.assertRaisesRegex(
            ValueError,
            "application not found",
        ):
            record_identity_check(
                999999,
                **self.defaults,
            )

    def test_nonpending_application_rejected(self):
        for status in (
            "draft",
            "approved",
            "additional_information_required",
            "rejected",
            "revoked",
        ):
            with self.subTest(status=status):
                self.update_application(status=status)

                with self.assertRaisesRegex(
                    ValueError,
                    "must be pending review",
                ):
                    self.record()

        self.assertEqual(self.history(), [])

    def test_deleted_profile_rejected(self):
        self.update_profile(status="deleted")

        with self.assertRaisesRegex(
            ValueError,
            "Provider profile not found",
        ):
            self.record()

    def test_state_mismatch_rejected(self):
        self.update_profile(state_code="NV")

        with self.assertRaisesRegex(
            ValueError,
            "states do not match",
        ):
            self.record()

    def test_all_verification_pathways_supported(self):
        for pathway in ("yes", "no", "unsure"):
            with self.subTest(pathway=pathway):
                self.update_application(
                    court_listed=pathway,
                )

                result = self.record()

                self.assertEqual(
                    result["status"],
                    "verified",
                )

        self.assertEqual(len(self.history()), 3)

    def test_historical_attempts_preserved(self):
        first = self.record(status="inconclusive")
        second = self.record(status="verified")

        rows = self.history()

        self.assertEqual(
            [row["identity_check_id"] for row in rows],
            [
                first["identity_check_id"],
                second["identity_check_id"],
            ],
        )

        self.assertEqual(rows[0]["status"], "inconclusive")
        self.assertEqual(rows[1]["status"], "verified")

    def test_latest_failed_check_supersedes_verified(self):
        self.record(status="verified")

        failed = self.record(status="failed")

        self.assertEqual(self.latest(), failed)
        self.assertEqual(self.latest()["status"], "failed")
        self.assertEqual(len(self.history()), 2)

    def test_latest_inconclusive_supersedes_verified(self):
        self.record(status="verified")

        inconclusive = self.record(
            status="inconclusive",
        )

        self.assertEqual(self.latest(), inconclusive)

    def test_successful_reverification(self):
        self.record(status="failed")

        verified = self.record(status="verified")

        self.assertEqual(self.latest(), verified)

    def test_identity_history_isolated_by_application(self):
        self.record()

        self.assertEqual(
            list_identity_checks(
                999999,
                self.database,
            ),
            [],
        )

        self.assertIsNone(
            latest_identity_check(
                999999,
                self.database,
            )
        )

    def test_identity_verification_does_not_approve(self):
        self.record()

        with closing(connect(self.database)) as db:
            application = db.execute("""
                SELECT status, approved_at
                FROM provider_verifications
                WHERE verification_id = ?
            """, (self.verification_id,)).fetchone()

            profile = db.execute("""
                SELECT status
                FROM registrations
                WHERE account_email = ?
            """, (EMAIL,)).fetchone()

        self.assertEqual(application["status"], "pending")
        self.assertIsNone(application["approved_at"])
        self.assertEqual(profile["status"], "hidden")

    def test_invalid_attempt_preserves_existing_history(self):
        first = self.record()

        with self.assertRaises(ValueError):
            self.record(
                verified_last_name="Different",
            )

        self.assertEqual(self.history(), [first])
        self.assertEqual(self.latest(), first)


if __name__ == "__main__":
    unittest.main()
