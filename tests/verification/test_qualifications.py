"""Tests for administrative professional qualification checks."""

import tempfile
import unittest

from pathlib import Path
from contextlib import closing

from backend.registration.database import connect, initialize

from backend.verification.qualifications import (
    QUALIFICATION_TYPES,
    record_qualification_check,
    list_qualification_checks,
    latest_qualification_checks,
    validate_expiration,
)


EMAIL = "provider@example.invalid"


class QualificationTests(unittest.TestCase):

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)

        self.path = Path(temp.name) / "registration.db"
        initialize(self.path)

        with closing(connect(self.path)) as db, db:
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

            self.vid = cursor.lastrowid

        self.defaults = {
            "expected_submission_revision": 1,
            "qualification_type": "trustline_registration",
            "status": "confirmed",
            "reviewed_by": "administrator",
            "review_notes": "Qualification independently reviewed.",
            "evidence_reference": "Official registry confirmation",
            "database_path": self.path,
        }

    def record(self, **overrides):
        return record_qualification_check(
            self.vid,
            **{**self.defaults, **overrides},
        )

    def history(self):
        return list_qualification_checks(
            self.vid,
            self.path,
        )

    def latest(self):
        return latest_qualification_checks(
            self.vid,
            self.path,
        )

    def execute(self, sql, parameters=()):
        with closing(connect(self.path)) as db, db:
            db.execute(sql, parameters)

    def test_confirmed_qualification(self):
        result = self.record()

        self.assertEqual(result["status"], "confirmed")
        self.assertEqual(
            result["qualification_type"],
            "trustline_registration",
        )
        self.assertEqual(
            result["reviewed_by"],
            "administrator",
        )
        self.assertTrue(result["checked_at"])
        self.assertEqual(len(self.history()), 1)

    def test_empty_history(self):
        self.assertEqual(self.history(), [])
        self.assertEqual(self.latest(), {})

    def test_failed_qualification(self):
        result = self.record(
            status="failed",
            evidence_reference=None,
        )
        self.assertEqual(result["status"], "failed")

    def test_inconclusive_qualification(self):
        result = self.record(
            status="inconclusive",
            evidence_reference=None,
        )
        self.assertEqual(result["status"], "inconclusive")

    def test_not_applicable_qualification(self):
        result = self.record(
            status="not_applicable",
            evidence_reference="Documented exception.",
        )
        self.assertEqual(result["status"], "not_applicable")

    def test_confirmed_requires_evidence(self):
        with self.assertRaisesRegex(
            ValueError, "Evidence reference",
        ):
            self.record(evidence_reference=None)

    def test_not_applicable_requires_evidence(self):
        with self.assertRaisesRegex(
            ValueError, "Evidence reference",
        ):
            self.record(
                status="not_applicable",
                evidence_reference=None,
            )

    def test_blank_evidence_rejected(self):
        with self.assertRaisesRegex(
            ValueError, "Evidence reference",
        ):
            self.record(evidence_reference=" ")

    def test_invalid_qualification_type(self):
        with self.assertRaisesRegex(
            ValueError, "Unsupported qualification",
        ):
            self.record(
                qualification_type="unsupported",
            )

    def test_invalid_status(self):
        with self.assertRaisesRegex(
            ValueError, "Invalid qualification status",
        ):
            self.record(status="unsupported")

    def test_reviewer_required(self):
        with self.assertRaisesRegex(
            ValueError, "Reviewer is required",
        ):
            self.record(reviewed_by=" ")

    def test_review_notes_required(self):
        with self.assertRaisesRegex(
            ValueError, "Review notes are required",
        ):
            self.record(review_notes=" ")

    def test_text_normalization(self):
        result = self.record(
            reviewed_by=" administrator ",
            review_notes=" Reviewed. ",
            evidence_reference=" Official source ",
        )

        self.assertEqual(
            result["reviewed_by"], "administrator",
        )
        self.assertEqual(
            result["review_notes"], "Reviewed.",
        )
        self.assertEqual(
            result["evidence_reference"], "Official source",
        )

    def test_optional_expiration(self):
        self.assertIsNone(
            self.record()["valid_until"],
        )

    def test_valid_expiration(self):
        result = self.record(
            valid_until="2099-12-31",
        )
        self.assertEqual(
            result["valid_until"], "2099-12-31",
        )

    def test_expired_qualification_rejected(self):
        with self.assertRaisesRegex(
            ValueError, "expiration date has passed",
        ):
            self.record(valid_until="2000-01-01")

    def test_invalid_expiration_formats(self):
        for value in (
            "invalid",
            "2099-02-30",
            "20991231",
            123,
        ):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    validate_expiration(value)

    def test_unconfirmed_expiration_rejected(self):
        for status in (
            "failed",
            "inconclusive",
            "not_applicable",
        ):
            with self.subTest(status=status):
                with self.assertRaisesRegex(
                    ValueError,
                    "Only confirmed qualifications",
                ):
                    self.record(
                        status=status,
                        valid_until="2099-12-31",
                    )

    def test_unknown_application(self):
        with self.assertRaisesRegex(
            ValueError, "application not found",
        ):
            record_qualification_check(
                999999,
                **self.defaults,
            )

    def test_nonpending_application(self):
        for status in (
            "draft",
            "approved",
            "rejected",
            "revoked",
            "additional_information_required",
        ):
            with self.subTest(status=status):
                self.execute("""
                    UPDATE provider_verifications
                    SET status = ?
                """, (status,))

                with self.assertRaisesRegex(
                    ValueError, "pending review",
                ):
                    self.record()

        self.assertEqual(self.history(), [])

    def test_missing_profile(self):
        self.execute("DELETE FROM registrations")

        with self.assertRaisesRegex(
            ValueError, "profile not found",
        ):
            self.record()

    def test_deleted_profile(self):
        self.execute("""
            UPDATE registrations
            SET status = 'deleted'
        """)

        with self.assertRaisesRegex(
            ValueError, "profile not found",
        ):
            self.record()

    def test_state_mismatch(self):
        self.execute("""
            UPDATE registrations
            SET state_code = 'NV'
        """)

        with self.assertRaisesRegex(
            ValueError, "states do not match",
        ):
            self.record()

    def test_individual_agency_authorization_rejected(self):
        with self.assertRaisesRegex(
            ValueError, "requires an agency profile",
        ):
            self.record(
                qualification_type="agency_authorization",
            )

    def test_agency_authorization_supported(self):
        self.execute("""
            UPDATE registrations
            SET provider_type = 'agency',
                business_name = 'Example Agency'
        """)

        result = self.record(
            qualification_type="agency_authorization",
        )

        self.assertEqual(
            result["qualification_type"],
            "agency_authorization",
        )

    def test_all_qualification_types_supported(self):
        self.execute("""
            UPDATE registrations
            SET provider_type = 'agency',
                business_name = 'Example Agency'
        """)

        for kind in QUALIFICATION_TYPES:
            with self.subTest(kind=kind):
                self.record(
                    qualification_type=kind,
                )

        self.assertEqual(
            set(self.latest()),
            QUALIFICATION_TYPES,
        )

    def test_all_verification_pathways_supported(self):
        for pathway in ("yes", "no", "unsure"):
            with self.subTest(pathway=pathway):
                self.execute("""
                    UPDATE provider_verifications
                    SET court_listed = ?
                """, (pathway,))

                result = self.record()

                self.assertEqual(
                    result["status"], "confirmed",
                )

        self.assertEqual(len(self.history()), 3)

    def test_history_preserved(self):
        first = self.record()
        second = self.record(status="failed")

        self.assertEqual(
            self.history(),
            [first, second],
        )

    def test_latest_failed_supersedes_confirmed(self):
        self.record()
        failed = self.record(status="failed")

        self.assertEqual(
            self.latest()["trustline_registration"],
            failed,
        )

    def test_latest_inconclusive_supersedes_confirmed(self):
        self.record()
        latest = self.record(status="inconclusive")

        self.assertEqual(
            self.latest()["trustline_registration"],
            latest,
        )

    def test_successful_reverification(self):
        self.record(status="failed")
        confirmed = self.record()

        self.assertEqual(
            self.latest()["trustline_registration"],
            confirmed,
        )

    def test_qualification_decisions_are_independent(self):
        training = self.record(
            qualification_type="professional_training",
        )

        self.record()
        failed = self.record(status="failed")

        latest = self.latest()

        self.assertEqual(
            latest["professional_training"],
            training,
        )
        self.assertEqual(
            latest["trustline_registration"],
            failed,
        )

    def test_application_isolation(self):
        self.record()

        self.assertEqual(
            list_qualification_checks(
                999999, self.path,
            ),
            [],
        )
        self.assertEqual(
            latest_qualification_checks(
                999999, self.path,
            ),
            {},
        )

    def test_invalid_attempt_preserves_history(self):
        first = self.record()

        with self.assertRaises(ValueError):
            self.record(evidence_reference=None)

        self.assertEqual(self.history(), [first])

    def test_no_automatic_approval_or_publication(self):
        self.record()

        with closing(connect(self.path)) as db:
            application = db.execute("""
                SELECT status, approved_at
                FROM provider_verifications
            """).fetchone()

            profile = db.execute("""
                SELECT status
                FROM registrations
            """).fetchone()

        self.assertEqual(
            application["status"], "pending",
        )
        self.assertIsNone(application["approved_at"])
        self.assertEqual(profile["status"], "hidden")


if __name__ == "__main__":
    unittest.main()
