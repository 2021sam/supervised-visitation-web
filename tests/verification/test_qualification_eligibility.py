"""Tests for mandatory professional qualification validation."""

import tempfile
import unittest

from pathlib import Path
from contextlib import closing

from backend.registration.database import connect, initialize
from backend.verification.requirements import required_qualifications
from backend.verification.qualifications import record_qualification_check
from backend.verification.qualification_eligibility import (
    validate_qualification_eligibility,
)


EMAIL = "provider@example.invalid"


class QualificationEligibilityTests(unittest.TestCase):

    def setUp(self):
        self.revision = 1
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
                    submitted_at,
                    submission_revision
                )
                VALUES (
                    ?, 'yes', 'CA', 'pending',
                    CURRENT_TIMESTAMP, 1
                )
            """, (EMAIL,))

            self.vid = cursor.lastrowid

    def execute(self, sql, parameters=()):
        with closing(connect(self.path)) as db, db:
            db.execute(sql, parameters)

    def record(self, kind, status="confirmed", **overrides):
        values = {
            "expected_submission_revision": self.revision,
            "qualification_type": kind,
            "status": status,
            "reviewed_by": "administrator",
            "review_notes": "Qualification reviewed.",
            "evidence_reference": "Example supporting evidence",
            "database_path": self.path,
        }

        return record_qualification_check(
            self.vid,
            **{**values, **overrides},
        )

    def validate(
        self,
        method="court_directory",
        transaction=True,
        profile_overrides=None,
    ):
        with closing(connect(self.path)) as db, db:
            if transaction:
                db.execute("BEGIN IMMEDIATE")

            application = db.execute("""
                SELECT *
                FROM provider_verifications
                WHERE verification_id = ?
            """, (self.vid,)).fetchone()

            profile = dict(db.execute("""
                SELECT *
                FROM registrations
                WHERE account_email = ?
            """, (EMAIL,)).fetchone())

            profile.update(profile_overrides or {})

            return validate_qualification_eligibility(
                db,
                application,
                profile,
                method,
            )

    def ready(
        self,
        method="court_directory",
        provider_type="individual",
    ):
        requirements = required_qualifications(
            "CA",
            method,
            provider_type,
        )

        return {
            kind: self.record(kind)["qualification_check_id"]
            for kind in requirements
        }

    def make_agency(self):
        self.execute("""
            UPDATE registrations
            SET provider_type = 'agency',
                business_name = 'Example Agency'
        """)

    def make_manual(self):
        self.execute("""
            UPDATE provider_verifications
            SET court_listed = 'no'
        """)

    def test_court_individual_success(self):
        expected = self.ready()
        self.assertEqual(len(expected), 4)
        self.assertEqual(self.validate(), expected)

    def test_manual_individual_success(self):
        self.make_manual()

        expected = self.ready("credential_review")

        self.assertEqual(set(expected), {"professional_eligibility"})
        self.assertEqual(
            self.validate("credential_review"),
            expected,
        )

    def test_court_agency_success(self):
        self.make_agency()

        expected = self.ready(
            provider_type="agency",
        )

        self.assertEqual(len(expected), 5)
        self.assertEqual(self.validate(), expected)

    def test_manual_agency_success(self):
        self.make_agency()
        self.make_manual()

        expected = self.ready(
            "credential_review",
            "agency",
        )

        self.assertEqual(
            set(expected),
            {"professional_eligibility", "agency_authorization"},
        )
        self.assertEqual(
            self.validate("credential_review"),
            expected,
        )

    def test_missing_qualifications(self):
        with self.assertRaisesRegex(
            ValueError,
            "Missing qualification confirmation",
        ):
            self.validate()

    def test_each_mandatory_qualification_required(self):
        self.ready()

        for kind in required_qualifications(
            "CA", "court_directory", "individual"
        ):
            with self.subTest(kind=kind):
                self.execute("""
                    DELETE FROM verification_qualification_checks
                    WHERE qualification_type = ?
                """, (kind,))

                with self.assertRaisesRegex(
                    ValueError,
                    kind.replace("_", " "),
                ):
                    self.validate()

                self.record(kind)

    def test_manual_declaration_needs_no_duplicate_check(self):
        self.make_manual()
        expected = self.ready("credential_review")

        self.assertNotIn("qualifications_declaration", expected)
        self.assertEqual(
            self.validate("credential_review"),
            expected,
        )

    def test_agency_authorization_required(self):
        self.ready()
        self.make_agency()

        with self.assertRaisesRegex(
            ValueError,
            "agency authorization",
        ):
            self.validate()

    def test_latest_failed_blocks_approval(self):
        self.ready()
        self.record("trustline_registration", "failed")

        with self.assertRaisesRegex(
            ValueError,
            "Qualification is not confirmed",
        ):
            self.validate()

    def test_latest_inconclusive_blocks_approval(self):
        self.ready()
        self.record(
            "trustline_registration",
            "inconclusive",
        )

        with self.assertRaisesRegex(
            ValueError,
            "Qualification is not confirmed",
        ):
            self.validate()

    def test_not_applicable_blocks_approval(self):
        self.ready()
        self.record(
            "trustline_registration",
            "not_applicable",
        )

        with self.assertRaisesRegex(
            ValueError,
            "Qualification is not confirmed",
        ):
            self.validate()

    def test_successful_reverification(self):
        expected = self.ready()

        self.record("trustline_registration", "failed")
        latest = self.record("trustline_registration")

        expected["trustline_registration"] = (
            latest["qualification_check_id"]
        )

        self.assertEqual(self.validate(), expected)

    def test_expired_qualification(self):
        checks = self.ready()

        self.execute("""
            UPDATE verification_qualification_checks
            SET valid_until = '2000-01-01'
            WHERE qualification_check_id = ?
        """, (checks["trustline_registration"],))

        with self.assertRaisesRegex(
            ValueError,
            "Qualification has expired",
        ):
            self.validate()

    def test_valid_future_expiration(self):
        expected = self.ready()

        latest = self.record(
            "trustline_registration",
            valid_until="2099-12-31",
        )

        expected["trustline_registration"] = (
            latest["qualification_check_id"]
        )

        self.assertEqual(self.validate(), expected)

    def test_invalid_expiration(self):
        checks = self.ready()

        self.execute("""
            UPDATE verification_qualification_checks
            SET valid_until = 'invalid'
            WHERE qualification_check_id = ?
        """, (checks["trustline_registration"],))

        with self.assertRaisesRegex(
            ValueError,
            "Invalid qualification expiration",
        ):
            self.validate()

    def test_historical_qualification(self):
        checks = self.ready()

        self.execute("""
            UPDATE verification_qualification_checks
            SET checked_at = '2000-01-01 00:00:00'
            WHERE qualification_check_id = ?
        """, (checks["trustline_registration"],))

        with self.assertRaisesRegex(
            ValueError,
            "Current qualification confirmation required",
        ):
            self.validate()

    def test_missing_submission_date(self):
        self.ready()

        self.execute("""
            UPDATE provider_verifications
            SET submitted_at = NULL
        """)

        with self.assertRaisesRegex(
            ValueError,
            "Application submission date is required",
        ):
            self.validate()

    def test_active_transaction_required(self):
        self.ready()

        with self.assertRaisesRegex(
            ValueError,
            "active database transaction",
        ):
            self.validate(transaction=False)

    def test_nonpending_application(self):
        self.ready()

        for status in (
            "draft",
            "approved",
            "rejected",
            "additional_information_required",
        ):
            with self.subTest(status=status):
                self.execute("""
                    UPDATE provider_verifications
                    SET status = ?
                """, (status,))

                with self.assertRaisesRegex(
                    ValueError,
                    "pending review",
                ):
                    self.validate()

    def test_deleted_profile(self):
        self.ready()

        self.execute("""
            UPDATE registrations
            SET status = 'deleted'
        """)

        with self.assertRaisesRegex(
            ValueError,
            "Provider profile not found",
        ):
            self.validate()

    def test_account_mismatch(self):
        self.ready()

        with self.assertRaisesRegex(
            ValueError,
            "accounts do not match",
        ):
            self.validate(
                profile_overrides={
                    "account_email": "other@example.invalid",
                },
            )

    def test_state_mismatch(self):
        self.ready()

        self.execute("""
            UPDATE registrations
            SET state_code = 'NV'
        """)

        with self.assertRaisesRegex(
            ValueError,
            "states do not match",
        ):
            self.validate()

    def test_unconfigured_state(self):
        self.execute("""
            UPDATE registrations
            SET state_code = 'NV'
        """)

        self.execute("""
            UPDATE provider_verifications
            SET state_code = 'NV'
        """)

        with self.assertRaisesRegex(
            ValueError,
            "policy is not configured",
        ):
            self.validate()

    def test_invalid_verification_method(self):
        with self.assertRaisesRegex(
            ValueError,
            "Unsupported verification method",
        ):
            self.validate("unsupported")

    def test_invalid_provider_type(self):
        with self.assertRaisesRegex(
            ValueError,
            "Unsupported provider type",
        ):
            self.validate(
                profile_overrides={
                    "provider_type": "unsupported",
                },
            )

    def test_application_isolation(self):
        self.ready()

        with closing(connect(self.path)) as db, db:
            cursor = db.execute("""
                INSERT INTO provider_verifications (
                    account_email,
                    court_listed,
                    state_code,
                    status,
                    submitted_at
                )
                VALUES (
                    'other@example.invalid',
                    'yes', 'CA', 'pending',
                    CURRENT_TIMESTAMP
                )
            """)

            other_vid = cursor.lastrowid

        self.execute("""
            UPDATE verification_qualification_checks
            SET verification_id = ?
            WHERE qualification_type = 'trustline_registration'
        """, (other_vid,))

        with self.assertRaisesRegex(
            ValueError,
            "trustline registration",
        ):
            self.validate()

    def test_no_automatic_approval_or_publication(self):
        self.ready()
        self.validate()

        with closing(connect(self.path)) as db:
            application = db.execute("""
                SELECT status, approved_at
                FROM provider_verifications
                WHERE verification_id = ?
            """, (self.vid,)).fetchone()

            profile = db.execute("""
                SELECT status
                FROM registrations
                WHERE account_email = ?
            """, (EMAIL,)).fetchone()

        self.assertEqual(application["status"], "pending")
        self.assertIsNone(application["approved_at"])
        self.assertEqual(profile["status"], "hidden")


    def test_zero_application_revision(self):
        self.ready()

        self.execute("""
            UPDATE provider_verifications
            SET submission_revision = 0
        """)

        with self.assertRaisesRegex(
            ValueError, "valid application submission revision"
        ):
            self.validate()

    def test_legacy_qualification_revision(self):
        self.ready()

        self.execute("""
            UPDATE verification_qualification_checks
            SET submission_revision = 0
            WHERE qualification_type = 'trustline_registration'
        """)

        with self.assertRaisesRegex(
            ValueError,
            "Current qualification confirmation required",
        ):
            self.validate()

    def test_future_qualification_revision(self):
        self.ready()

        self.execute("""
            UPDATE verification_qualification_checks
            SET submission_revision = 2
            WHERE qualification_type = 'trustline_registration'
        """)

        with self.assertRaisesRegex(
            ValueError,
            "Current qualification confirmation required",
        ):
            self.validate()

    def test_each_qualification_requires_current_revision(self):
        self.ready()

        for kind in required_qualifications(
            "CA", "court_directory", "individual"
        ):
            with self.subTest(kind=kind):
                self.execute("""
                    UPDATE verification_qualification_checks
                    SET submission_revision = 0
                    WHERE qualification_type = ?
                """, (kind,))

                with self.assertRaisesRegex(
                    ValueError,
                    kind.replace("_", " "),
                ):
                    self.validate()

                self.record(kind)

        self.validate()

    def test_same_timestamp_historical_qualification(self):
        self.ready()

        self.execute("""
            UPDATE provider_verifications
            SET submission_revision = 2
        """)
        self.revision = 2

        self.execute("""
            UPDATE verification_qualification_checks
            SET checked_at = (
                SELECT submitted_at
                FROM provider_verifications
                WHERE verification_id = ?
            )
        """, (self.vid,))

        with self.assertRaisesRegex(
            ValueError,
            "Current qualification confirmation required",
        ):
            self.validate()

        expected = self.ready()

        self.assertEqual(self.validate(), expected)

    def test_latest_wrong_revision_cannot_fall_back(self):
        self.ready()

        latest = self.record("trustline_registration")

        self.execute("""
            UPDATE verification_qualification_checks
            SET submission_revision = 0
            WHERE qualification_check_id = ?
        """, (latest["qualification_check_id"],))

        with self.assertRaisesRegex(
            ValueError,
            "Current qualification confirmation required",
        ):
            self.validate()

    def test_manual_eligibility_revision_required(self):
        self.make_manual()
        self.ready("credential_review")

        self.execute("""
            UPDATE verification_qualification_checks
            SET submission_revision = 0
            WHERE qualification_type = 'professional_eligibility'
        """)

        with self.assertRaisesRegex(
            ValueError, "professional eligibility"
        ):
            self.validate("credential_review")

    def test_agency_authorization_revision_required(self):
        self.make_agency()
        self.ready(provider_type="agency")

        self.execute("""
            UPDATE verification_qualification_checks
            SET submission_revision = 0
            WHERE qualification_type = 'agency_authorization'
        """)

        with self.assertRaisesRegex(
            ValueError, "agency authorization"
        ):
            self.validate()


if __name__ == "__main__":
    unittest.main()
