"""Tests for professional approval eligibility."""

import tempfile
import unittest

from contextlib import closing
from pathlib import Path

from backend.registration.database import connect, initialize
from backend.registration.profiles import save_profile
from backend.verification.applications import save_application
from backend.verification.submission import submit_application
from backend.verification.identity import record_identity_check
from backend.verification.court_evidence import record_court_evidence
from backend.verification.requirements import CALIFORNIA_DOCUMENTS
from backend.verification.approval_eligibility import (
    validate_approval_eligibility,
)


EMAIL = "provider@example.invalid"


class ApprovalEligibilityTests(unittest.TestCase):

    def setUp(self):
        self.revision = 1
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "registration.db"
        initialize(self.path)

        save_profile(
            EMAIL,
            {
                "first_name": "Example",
                "last_name": "Provider",
                "provider_type": "individual",
                "phone": "9255550100",
                "zip_code": "94506",
                "city": "Danville",
                "county": "Contra Costa",
                "state_code": "CA",
            },
            database_path=self.path,
        )

        save_application(
            EMAIL, "yes", "CA",
            database_path=self.path,
        )

        submit_application(
            EMAIL,
            database_path=self.path,
        )

        with closing(connect(self.path)) as db:
            self.vid = db.execute("""
                SELECT verification_id
                FROM provider_verifications
                WHERE account_email = ?
            """, (EMAIL,)).fetchone()[0]

    def execute(self, sql, parameters=()):
        with closing(connect(self.path)) as db, db:
            db.execute(sql, parameters)

    def validate(self, method="court_directory"):
        with closing(connect(self.path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            application = db.execute("""
                SELECT *
                FROM provider_verifications
                WHERE verification_id = ?
            """, (self.vid,)).fetchone()

            return validate_approval_eligibility(
                db, application, method,
            )

    def identity(self, status="verified"):
        return record_identity_check(
            self.vid,
            expected_submission_revision=self.revision,
            status=status,
            reviewed_by="administrator",
            review_notes="Identity reviewed.",
            verified_first_name="Example",
            verified_last_name="Provider",
            database_path=self.path,
        )

    def court(self):
        return record_court_evidence(
            self.vid,
            expected_submission_revision=self.revision,
            court_name="Example Superior Court",
            state_code="CA",
            county="Contra Costa",
            source_url="https://court.example.invalid/providers.pdf",
            authorized_host="court.example.invalid",
            content_sha256="a" * 64,
            listed_name="Example Provider",
            listed_phone="9255550100",
            listed_email=EMAIL,
            extraction_method="docling",
            reviewed_by="administrator",
            review_notes="Official listing reviewed.",
            database_path=self.path,
        )

    def ready(self):
        self.identity()
        self.court()

    def manual(self, status="accepted"):
        self.execute("""
            UPDATE provider_verifications
            SET court_listed = 'no'
            WHERE verification_id = ?
        """, (self.vid,))

        self.identity()

        for kind in CALIFORNIA_DOCUMENTS:
            self.execute("""
                INSERT INTO verification_documents (
                    verification_id, document_type,
                    storage_key, content_type,
                    size_bytes, sha256, status
                )
                VALUES (?, ?, ?, 'application/pdf', 100, ?, ?)
            """, (self.vid, kind, kind, "b" * 64, status))

    def test_court_eligibility(self):
        identity = self.identity()
        court = self.court()
        result = self.validate()
        self.assertEqual(
            result["identity_check_id"],
            identity["identity_check_id"],
        )
        self.assertEqual(
            result["court_evidence_id"],
            court["evidence_id"],
        )
        self.assertEqual(
            result["verified_source_url"],
            court["source_url"],
        )

    def test_manual_eligibility(self):
        self.manual()
        result = self.validate("credential_review")
        self.assertEqual(
            result["accepted_documents"],
            list(CALIFORNIA_DOCUMENTS),
        )

    def test_missing_identity(self):
        self.court()
        with self.assertRaisesRegex(ValueError, "Successful identity"):
            self.validate()

    def test_latest_failed_identity(self):
        self.ready()
        self.identity("failed")
        with self.assertRaisesRegex(ValueError, "Successful identity"):
            self.validate()

    def test_latest_inconclusive_identity(self):
        self.ready()
        self.identity("inconclusive")
        with self.assertRaisesRegex(ValueError, "Successful identity"):
            self.validate()

    def test_identity_reverification(self):
        self.ready()
        self.identity("failed")
        latest = self.identity()
        self.assertEqual(
            self.validate()["identity_check_id"],
            latest["identity_check_id"],
        )

    def test_stale_identity(self):
        self.ready()
        self.execute("""
            UPDATE verification_identity_checks
            SET checked_at = '2000-01-01 00:00:00'
        """)
        with self.assertRaisesRegex(ValueError, "Current identity"):
            self.validate()

    def test_unsupported_identity_method(self):
        self.ready()
        self.execute("""
            UPDATE verification_identity_checks
            SET method = 'third_party',
                external_reference = 'test'
        """)
        with self.assertRaisesRegex(ValueError, "not supported"):
            self.validate()

    def test_identity_mismatch(self):
        self.ready()
        self.execute("""
            UPDATE registrations SET last_name = 'Different'
        """)
        with self.assertRaisesRegex(ValueError, "Verified identity"):
            self.validate()

    def test_missing_court_evidence(self):
        self.identity()
        with self.assertRaisesRegex(ValueError, "Confirmed official"):
            self.validate()

    def test_stale_court_evidence(self):
        self.ready()
        self.execute("""
            UPDATE verification_court_evidence
            SET confirmed_at = '2000-01-01 00:00:00'
        """)
        with self.assertRaisesRegex(ValueError, "Current court"):
            self.validate()

    def test_court_state_mismatch(self):
        self.ready()
        self.execute("""
            UPDATE verification_court_evidence SET state_code = 'NV'
        """)
        with self.assertRaisesRegex(ValueError, "Court evidence state"):
            self.validate()

    def test_court_identity_mismatch(self):
        self.ready()
        self.execute("""
            UPDATE verification_court_evidence
            SET listed_name = 'Different Provider'
        """)
        with self.assertRaisesRegex(ValueError, "does not match"):
            self.validate()

    def test_unsure_path(self):
        self.ready()
        self.execute("""
            UPDATE provider_verifications SET court_listed = 'unsure'
        """)
        self.assertEqual(
            self.validate()["verification_method"],
            "court_directory",
        )

    def test_manual_cannot_use_court_path(self):
        self.manual()
        with self.assertRaisesRegex(ValueError, "not using court"):
            self.validate()

    def test_court_cannot_use_manual_path(self):
        self.ready()
        with self.assertRaisesRegex(ValueError, "not using manual"):
            self.validate("credential_review")

    def test_pending_credentials(self):
        self.manual("pending")
        with self.assertRaisesRegex(ValueError, "Accepted credential"):
            self.validate("credential_review")

    def test_rejected_credentials(self):
        self.manual()
        self.execute("""
            UPDATE verification_documents
            SET status = 'rejected'
            WHERE document_type = 'professional_training'
        """)
        with self.assertRaisesRegex(ValueError, "professional training"):
            self.validate("credential_review")

    def test_missing_credential(self):
        self.manual()
        self.execute("""
            DELETE FROM verification_documents
            WHERE document_type = 'trustline_registration'
        """)
        with self.assertRaisesRegex(ValueError, "trustline registration"):
            self.validate("credential_review")

    def test_missing_all_credentials(self):
        self.manual()
        self.execute("DELETE FROM verification_documents")
        with self.assertRaisesRegex(ValueError, "Accepted credential"):
            self.validate("credential_review")

    def test_unknown_state(self):
        self.execute("""
            UPDATE provider_verifications SET state_code = 'NV'
        """)
        self.execute("""
            UPDATE registrations SET state_code = 'NV'
        """)
        with self.assertRaisesRegex(ValueError, "not configured"):
            self.validate()

    def test_deleted_profile(self):
        self.ready()
        self.execute("""
            UPDATE registrations SET status = 'deleted'
        """)
        with self.assertRaisesRegex(ValueError, "profile not found"):
            self.validate()

    def test_missing_profile(self):
        self.ready()
        self.execute("DELETE FROM registrations")
        with self.assertRaisesRegex(ValueError, "profile not found"):
            self.validate()

    def test_profile_state_mismatch(self):
        self.ready()
        self.execute("""
            UPDATE registrations SET state_code = 'NV'
        """)
        with self.assertRaisesRegex(ValueError, "states do not match"):
            self.validate()

    def test_unverified_email(self):
        self.ready()
        self.execute("""
            UPDATE registrations SET email_verified_at = NULL
        """)
        with self.assertRaisesRegex(ValueError, "Email verification"):
            self.validate()

    def test_incomplete_profile(self):
        self.ready()
        self.execute("""
            UPDATE registrations SET phone = ''
        """)
        with self.assertRaisesRegex(ValueError, "Complete the following"):
            self.validate()

    def test_nonpending_application(self):
        for status in (
            "draft", "approved", "rejected",
            "revoked", "additional_information_required",
        ):
            with self.subTest(status=status):
                self.execute("""
                    UPDATE provider_verifications SET status = ?
                """, (status,))
                with self.assertRaisesRegex(ValueError, "pending review"):
                    self.validate()

    def test_invalid_method(self):
        with self.assertRaisesRegex(ValueError, "Unsupported"):
            self.validate("invalid")

    def test_transaction_required(self):
        with closing(connect(self.path)) as db:
            application = db.execute("""
                SELECT * FROM provider_verifications
            """).fetchone()
            with self.assertRaisesRegex(ValueError, "active database"):
                validate_approval_eligibility(
                    db, application, "court_directory",
                )

    def test_no_approval_or_publication(self):
        self.ready()
        self.validate()

        with closing(connect(self.path)) as db:
            application = db.execute("""
                SELECT * FROM provider_verifications
            """).fetchone()

            profile = db.execute("""
                SELECT status FROM registrations
            """).fetchone()

            events = db.execute("""
                SELECT COUNT(*) FROM verification_review_events
            """).fetchone()[0]

        self.assertEqual(application["status"], "pending")
        self.assertIsNone(application["approved_at"])
        self.assertIsNone(application["verification_method"])
        self.assertEqual(profile["status"], "hidden")
        self.assertEqual(events, 0)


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

    def test_legacy_identity_revision(self):
        self.ready()

        self.execute("""
            UPDATE verification_identity_checks
            SET submission_revision = 0
        """)

        with self.assertRaisesRegex(
            ValueError, "Current identity"
        ):
            self.validate()

    def test_legacy_court_revision(self):
        self.ready()

        self.execute("""
            UPDATE verification_court_evidence
            SET submission_revision = 0
        """)

        with self.assertRaisesRegex(
            ValueError, "Current court"
        ):
            self.validate()

    def test_future_identity_revision(self):
        self.ready()

        self.execute("""
            UPDATE verification_identity_checks
            SET submission_revision = 2
        """)

        with self.assertRaisesRegex(
            ValueError, "Current identity"
        ):
            self.validate()

    def test_future_court_revision(self):
        self.ready()

        self.execute("""
            UPDATE verification_court_evidence
            SET submission_revision = 2
        """)

        with self.assertRaisesRegex(
            ValueError, "Current court"
        ):
            self.validate()

    def test_resubmission_requires_current_evidence(self):
        from backend.verification.application_review import (
            review_application,
        )

        self.ready()
        self.validate()

        review_application(
            self.vid,
            "additional_information_required",
            "administrator",
            "Additional information required.",
            expected_submission_revision=self.revision,
            database_path=self.path,
        )

        submit_application(
            EMAIL,
            database_path=self.path,
        )
        self.revision += 1

        # Simulate identical timestamps across submissions.
        self.execute("""
            UPDATE verification_identity_checks
            SET checked_at = (
                SELECT submitted_at
                FROM provider_verifications
                WHERE verification_id = ?
            )
        """, (self.vid,))

        self.execute("""
            UPDATE verification_court_evidence
            SET confirmed_at = (
                SELECT submitted_at
                FROM provider_verifications
                WHERE verification_id = ?
            )
        """, (self.vid,))

        with self.assertRaisesRegex(
            ValueError, "Current identity"
        ):
            self.validate()

        identity = self.identity()

        self.assertEqual(
            identity["submission_revision"], 2
        )

        with self.assertRaisesRegex(
            ValueError, "Current court"
        ):
            self.validate()

        court = self.court()

        self.assertEqual(
            court["submission_revision"], 2
        )

        result = self.validate()

        self.assertEqual(
            result["identity_check_id"],
            identity["identity_check_id"],
        )

        self.assertEqual(
            result["court_evidence_id"],
            court["evidence_id"],
        )

    def test_manual_historical_identity_blocked(self):
        self.manual()

        self.execute("""
            UPDATE verification_identity_checks
            SET submission_revision = 0
        """)

        with self.assertRaisesRegex(
            ValueError, "Current identity"
        ):
            self.validate("credential_review")

    def test_latest_wrong_revision_cannot_fall_back(self):
        self.ready()

        latest = self.identity()

        self.execute("""
            UPDATE verification_identity_checks
            SET submission_revision = 0
            WHERE identity_check_id = ?
        """, (latest["identity_check_id"],))

        with self.assertRaisesRegex(
            ValueError, "Current identity"
        ):
            self.validate()


if __name__ == "__main__":
    unittest.main()
