"""Independent tests for professional publication eligibility."""

import unittest
from unittest.mock import patch

from contextlib import closing
from datetime import datetime, timedelta, timezone

from backend.registration.database import connect
from backend.publication.eligibility import (
    PublicationEligibilityError,
    validate_professional_approval,
    is_credentialed,
    validate_publication_eligibility,
    validate_approval_expiration,
)

import test_application_approval as fixtures


class PublicationEligibilityTests(unittest.TestCase):

    def setUp(self):
        self.fixture = fixtures.ApplicationApprovalTests()
        self.addCleanup(self.fixture.doCleanups)
        self.fixture.setUp()

    def approve_provider(self, method="court_directory"):
        self.fixture.ready(method)

        from backend.verification.application_approval import (
            approve_application,
        )

        return approve_application(
            verification_id=self.fixture.vid,
            expected_submission_revision=1,
            verification_method=method,
            reviewed_by="administrator",
            database_path=self.fixture.path,
            storage_path=self.fixture.storage,
        )

    def validate(self, complete=False):
        with closing(connect(self.fixture.path)) as db:
            db.execute("BEGIN")

            profile = db.execute("""
                SELECT *
                FROM registrations
                LIMIT 1
            """).fetchone()

            validator = (
                validate_publication_eligibility
                if complete
                else validate_professional_approval
            )

            return validator(db, profile)

    def test_approved_court_directory_provider(self):
        approval = self.approve_provider()

        result = self.validate()

        self.assertEqual(
            result["approval_id"],
            approval["approval_id"],
        )
        self.assertEqual(
            result["verification_id"],
            self.fixture.vid,
        )
        self.assertEqual(
            result["submission_revision"],
            1,
        )
        self.assertEqual(
            result["verification_method"],
            "court_directory",
        )

    def test_approved_manual_provider(self):
        approval = self.approve_provider(
            "credential_review"
        )

        result = self.validate()

        self.assertEqual(
            result["approval_id"],
            approval["approval_id"],
        )
        self.assertEqual(
            result["verification_method"],
            "credential_review",
        )

    def test_missing_verification_application(self):
        self.fixture.prepare()

        self.fixture.execute("""
            DELETE FROM provider_verifications
        """)

        with self.assertRaisesRegex(
            PublicationEligibilityError,
            "Professional verification is required",
        ):
            self.validate()

    def test_unapproved_statuses(self):
        self.fixture.prepare()

        for status in (
            "draft",
            "pending",
            "additional_information_required",
            "rejected",
            "revoked",
        ):
            with self.subTest(status=status):
                self.fixture.execute(
                    "UPDATE provider_verifications "
                    "SET status = '" + status + "'"
                )

                with self.assertRaisesRegex(
                    PublicationEligibilityError,
                    "approval is required",
                ):
                    self.validate()

    def test_approved_status_without_evidence(self):
        self.fixture.prepare()

        self.fixture.execute("""
            UPDATE provider_verifications
            SET status = 'approved',
                approved_at = CURRENT_TIMESTAMP,
                verification_method = 'court_directory'
        """)

        with self.assertRaisesRegex(
            PublicationEligibilityError,
            "approval evidence is missing",
        ):
            self.validate()

    def test_deleted_profile(self):
        self.approve_provider()

        self.fixture.execute("""
            UPDATE registrations
            SET status = 'deleted'
        """)

        with self.assertRaisesRegex(
            PublicationEligibilityError,
            "profile has been deleted",
        ):
            self.validate()

    def test_changed_jurisdiction(self):
        self.approve_provider()

        self.fixture.execute("""
            UPDATE registrations
            SET state_code = 'NV'
        """)

        with self.assertRaisesRegex(
            PublicationEligibilityError,
            "jurisdiction has changed",
        ):
            self.validate()

    def test_invalid_submission_revision(self):
        self.approve_provider()

        self.fixture.execute("""
            UPDATE provider_verifications
            SET submission_revision = 0
        """)

        with self.assertRaisesRegex(
            PublicationEligibilityError,
            "revision is invalid",
        ):
            self.validate()

    def test_approval_revision_mismatch(self):
        self.approve_provider()

        self.fixture.execute("""
            UPDATE provider_verifications
            SET submission_revision = 2
        """)

        with self.assertRaisesRegex(
            PublicationEligibilityError,
            "approval evidence is missing",
        ):
            self.validate()

    def test_missing_approval_date(self):
        self.approve_provider()

        self.fixture.execute("""
            UPDATE provider_verifications
            SET approved_at = NULL
        """)

        with self.assertRaisesRegex(
            PublicationEligibilityError,
            "approval date is missing",
        ):
            self.validate()

    def test_approval_date_mismatch(self):
        self.approve_provider()

        self.fixture.execute("""
            UPDATE provider_verifications
            SET approved_at = '2000-01-01 00:00:00'
        """)

        with self.assertRaisesRegex(
            PublicationEligibilityError,
            "approval evidence is missing",
        ):
            self.validate()

    def test_approval_method_mismatch(self):
        self.approve_provider()

        self.fixture.execute("""
            UPDATE provider_verifications
            SET verification_method = 'credential_review'
        """)

        with self.assertRaisesRegex(
            PublicationEligibilityError,
            "approval evidence is missing",
        ):
            self.validate()

    def test_missing_approval_snapshot(self):
        self.approve_provider()

        self.fixture.execute("""
            DELETE FROM verification_approvals
        """)

        with self.assertRaisesRegex(
            PublicationEligibilityError,
            "approval evidence is missing",
        ):
            self.validate()

    def test_invalid_approval_audit_event(self):
        self.approve_provider()

        self.fixture.execute("""
            UPDATE verification_review_events
            SET new_status = 'rejected'
            WHERE action = 'application_approved'
        """)

        with self.assertRaisesRegex(
            PublicationEligibilityError,
            "approval evidence is missing",
        ):
            self.validate()

    def test_revoked_approval(self):
        self.approve_provider()

        self.fixture.execute("""
            UPDATE provider_verifications
            SET status = 'revoked'
        """)

        with self.assertRaisesRegex(
            PublicationEligibilityError,
            "approval is required",
        ):
            self.validate()

    def test_expired_approval(self):
        self.approve_provider()

        self.fixture.execute("""
            UPDATE provider_verifications
            SET expires_at = '2000-01-01 00:00:00'
        """)

        with self.assertRaisesRegex(
            PublicationEligibilityError,
            "verification has expired",
        ):
            self.validate()

    def test_future_expiration(self):
        self.approve_provider()

        self.fixture.execute("""
            UPDATE provider_verifications
            SET expires_at = datetime('now', '+1 day')
        """)

        result = self.validate()

        self.assertIsNotNone(result["expires_at"])

    def test_invalid_expiration(self):
        self.approve_provider()

        self.fixture.execute("""
            UPDATE provider_verifications
            SET expires_at = 'invalid-date'
        """)

        with self.assertRaisesRegex(
            PublicationEligibilityError,
            "expiration is invalid",
        ):
            self.validate()

    def test_null_expiration(self):
        self.approve_provider()

        result = self.validate()

        self.assertIsNone(result["expires_at"])

    def test_timezone_aware_expiration(self):
        now = datetime.now(timezone.utc)

        validate_approval_expiration(
            (now + timedelta(days=1)).isoformat()
        )

        with self.assertRaisesRegex(
            PublicationEligibilityError,
            "verification has expired",
        ):
            validate_approval_expiration(
                (now - timedelta(days=1)).isoformat()
            )

    def test_complete_eligibility_fails_closed(self):
        self.approve_provider()

        with self.assertRaisesRegex(
            PublicationEligibilityError,
            "Required provider agreements and publication consent",
        ):
            self.validate(complete=True)

    def test_legacy_terms_acceptance_is_insufficient(self):
        self.approve_provider()

        self.fixture.execute("""
            UPDATE registrations
            SET terms_accepted = 1,
                terms_accepted_at = CURRENT_TIMESTAMP
        """)

        with self.assertRaisesRegex(
            PublicationEligibilityError,
            "Required provider agreements and publication consent",
        ):
            self.validate(complete=True)

    def test_active_status_cannot_bypass_agreement(self):
        self.fixture.prepare()

        self.fixture.execute("""
            UPDATE registrations
            SET status = 'active'
        """)

        with self.assertRaisesRegex(
            PublicationEligibilityError,
            "Required provider agreements and publication consent",
        ):
            self.validate(complete=True)

    def credentialed(self):
        with closing(connect(self.fixture.path)) as db:
            profile = db.execute(
                "SELECT * FROM registrations LIMIT 1"
            ).fetchone()
            return is_credentialed(db, profile)

    def test_unverified_listing_with_consent(self):
        self.fixture.prepare()
        self.fixture.execute("DELETE FROM provider_verifications")

        with patch(
            "backend.registration.agreements.has_accepted_agreement",
            return_value=True,
        ):
            self.validate(complete=True)

        self.assertFalse(self.credentialed())

    def test_listing_status_policy(self):
        self.fixture.prepare()

        allowed = (
            "draft",
            "pending",
            "additional_information_required",
        )

        blocked = ("rejected", "revoked")

        with patch(
            "backend.registration.agreements.has_accepted_agreement",
            return_value=True,
        ):
            for status in allowed + blocked:
                with self.subTest(status=status):
                    self.fixture.execute(
                        "UPDATE provider_verifications "
                        "SET status = '" + status + "'"
                    )

                    if status in blocked:
                        with self.assertRaisesRegex(
                            PublicationEligibilityError,
                            "prevents publication",
                        ):
                            self.validate(complete=True)
                    else:
                        self.validate(complete=True)

                    self.assertFalse(self.credentialed())

    def test_approval_automatically_grants_credentialed_status(self):
        self.approve_provider()
        self.assertTrue(self.credentialed())

    def test_expiration_removes_credentials_not_listing(self):
        self.approve_provider()
        self.assertTrue(self.credentialed())

        self.fixture.execute("""
            UPDATE provider_verifications
            SET expires_at = '2000-01-01 00:00:00'
        """)

        self.assertFalse(self.credentialed())

        with patch(
            "backend.registration.agreements.has_accepted_agreement",
            return_value=True,
        ):
            self.validate(complete=True)

    def test_missing_evidence_prevents_credentialed_status(self):
        self.approve_provider()
        self.assertTrue(self.credentialed())

        self.fixture.execute(
            "DELETE FROM verification_approvals"
        )

        self.assertFalse(self.credentialed())

    def test_validation_does_not_modify_database(self):
        self.approve_provider()

        before = self.fixture.path.read_bytes()

        self.validate()

        with self.assertRaises(PublicationEligibilityError):
            self.validate(complete=True)

        self.assertEqual(
            self.fixture.path.read_bytes(),
            before,
        )


if __name__ == "__main__":
    unittest.main()
