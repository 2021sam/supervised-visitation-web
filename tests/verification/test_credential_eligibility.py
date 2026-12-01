"""Tests for accepted credential audit and file integrity."""

import tempfile
import unittest

from contextlib import closing
from io import BytesIO
from pathlib import Path

from PIL import Image

from backend.registration.database import connect, initialize
from backend.registration.profiles import save_profile

from backend.verification.applications import save_application
from backend.verification.application_review import review_application
from backend.verification.submission import submit_application
from backend.verification.documents import save_document
from backend.verification.document_review import review_document
from backend.verification.requirements import CALIFORNIA_DOCUMENTS
from backend.verification.credential_eligibility import (
    validate_credential_eligibility,
)


EMAIL = "provider@example.invalid"
KIND = "professional_training"


class CredentialEligibilityTests(unittest.TestCase):

    def setUp(self):
        self.revision = 1
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)

        self.root = Path(temp.name)
        self.path = self.root / "registration.db"
        self.storage = self.root / "credentials"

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
                "state_code": "CA",
                "county": "Contra Costa",
            },
            database_path=self.path,
        )

        save_application(
            EMAIL,
            "no",
            "CA",
            database_path=self.path,
        )

        for kind in CALIFORNIA_DOCUMENTS:
            self.upload(kind)

        submit_application(EMAIL, self.path)

        with closing(connect(self.path)) as db:
            self.vid = db.execute("""
                SELECT verification_id
                FROM provider_verifications
                WHERE account_email = ?
            """, (EMAIL,)).fetchone()[0]

    def execute(self, sql, parameters=()):
        with closing(connect(self.path)) as db, db:
            db.execute(sql, parameters)

    def upload(self, kind=KIND, color="white"):
        output = BytesIO()

        Image.new("RGB", (20, 20), color).save(
            output,
            format="PNG",
        )

        return save_document(
            EMAIL,
            kind,
            output.getvalue(),
            database_path=self.path,
            storage_path=self.storage,
        )

    def document(self, kind=KIND):
        with closing(connect(self.path)) as db:
            return dict(db.execute("""
                SELECT *
                FROM verification_documents
                WHERE verification_id = ?
                  AND document_type = ?
            """, (self.vid, kind)).fetchone())

    def review(self, kind=KIND, decision="accepted"):
        document = self.document(kind)

        return review_document(
            self.vid,
            document["document_id"],
            document["sha256"],
            decision,
            "administrator",
            expected_submission_revision=self.revision,
            notes="Credential reviewed.",
            database_path=self.path,
        )

    def ready(self):
        return {
            kind: self.review(kind)
            for kind in CALIFORNIA_DOCUMENTS
        }

    def validate(self):
        with closing(connect(self.path)) as db:
            db.execute("BEGIN IMMEDIATE")

            application = db.execute("""
                SELECT *
                FROM provider_verifications
                WHERE verification_id = ?
            """, (self.vid,)).fetchone()

            return validate_credential_eligibility(
                db,
                application,
                self.storage,
            )

    def reopen(self):
        review_application(
            self.vid,
            "additional_information_required",
            "administrator",
            "Additional information required.",
            expected_submission_revision=self.revision,
            database_path=self.path,
        )

    def stored_file(self):
        return self.storage / self.document()["storage_key"]


    def review_snapshot(self):
        with closing(connect(self.path)) as db:
            return {
                table: [
                    dict(row)
                    for row in db.execute(
                        f"SELECT * FROM {table} ORDER BY rowid"
                    )
                ]
                for table in (
                    "provider_verifications",
                    "verification_documents",
                    "verification_review_events",
                )
            }

    def assert_stale_document_review_rejected(self, decision):
        original = self.document()

        self.reopen()
        submit_application(EMAIL, self.path)
        self.revision += 1

        before = self.review_snapshot()
        original_bytes = self.stored_file().read_bytes()

        application = before["provider_verifications"][0]

        self.assertEqual(
            application["submission_revision"],
            2,
        )

        self.assertEqual(
            application["status"],
            "pending",
        )

        self.assertEqual(self.document(), original)

        # Administrator is still reviewing revision 1.
        self.revision = 1

        try:
            with self.assertRaisesRegex(
                ValueError,
                "submission revision has changed",
            ):
                self.review(decision=decision)
        finally:
            self.revision = 2

        self.assertEqual(
            self.review_snapshot(),
            before,
        )

        self.assertEqual(
            self.stored_file().read_bytes(),
            original_bytes,
        )

        # The same decision is valid for the current revision.
        result = self.review(decision=decision)

        self.assertEqual(
            result["status"],
            decision,
        )

    def test_stale_document_acceptance_rejected(self):
        self.assert_stale_document_review_rejected(
            "accepted"
        )

    def test_stale_document_rejection_blocked(self):
        self.assert_stale_document_review_rejected(
            "rejected"
        )

    def test_all_credentials_accepted(self):
        reviews = self.ready()
        result = self.validate()

        self.assertEqual(len(result), 4)

        for evidence in result:
            kind = evidence["document_type"]
            review = reviews[kind]

            self.assertEqual(
                evidence["document_id"],
                review["document_id"],
            )

            self.assertEqual(
                evidence["sha256"],
                review["sha256"],
            )

            self.assertEqual(
                evidence["acceptance_event_id"],
                review["event_id"],
            )

            self.assertNotIn("storage_key", evidence)
            self.assertNotIn("data", evidence)

    def test_review_timestamp_matches_audit(self):
        review = self.review()

        with closing(connect(self.path)) as db:
            event = db.execute("""
                SELECT created_at
                FROM verification_review_events
                WHERE event_id = ?
            """, (review["event_id"],)).fetchone()

        self.assertEqual(
            review["reviewed_at"],
            event["created_at"],
        )

    def test_missing_credential(self):
        self.ready()

        self.execute("""
            DELETE FROM verification_documents
            WHERE document_type = ?
        """, (KIND,))

        with self.assertRaisesRegex(
            ValueError, "Accepted credential required"
        ):
            self.validate()

    def test_pending_credential(self):
        with self.assertRaisesRegex(
            ValueError, "Accepted credential required"
        ):
            self.validate()

    def test_rejected_credential(self):
        self.ready()
        self.review(decision="rejected")

        with self.assertRaisesRegex(
            ValueError, "Accepted credential required"
        ):
            self.validate()

    def test_missing_acceptance_audit(self):
        self.ready()

        self.execute("""
            DELETE FROM verification_review_events
            WHERE document_type = ?
        """, (KIND,))

        with self.assertRaisesRegex(
            ValueError, "acceptance audit required"
        ):
            self.validate()

    def test_latest_rejection_blocks_acceptance(self):
        self.ready()
        self.review(decision="rejected")

        self.execute("""
            UPDATE verification_documents
            SET status = 'accepted'
            WHERE document_type = ?
        """, (KIND,))

        with self.assertRaisesRegex(
            ValueError, "acceptance audit required"
        ):
            self.validate()

    def test_acceptance_fingerprint_mismatch(self):
        self.ready()

        self.execute("""
            UPDATE verification_review_events
            SET document_sha256 = ?
            WHERE document_type = ?
        """, ("0" * 64, KIND))

        with self.assertRaisesRegex(
            ValueError, "fingerprint mismatch"
        ):
            self.validate()

    def test_reviewer_mismatch(self):
        self.ready()

        self.execute("""
            UPDATE verification_documents
            SET reviewed_by = 'another-reviewer'
            WHERE document_type = ?
        """, (KIND,))

        with self.assertRaisesRegex(
            ValueError, "metadata mismatch"
        ):
            self.validate()

    def test_review_timestamp_mismatch(self):
        self.ready()

        self.execute("""
            UPDATE verification_documents
            SET reviewed_at = '2000-01-01 00:00:00'
            WHERE document_type = ?
        """, (KIND,))

        with self.assertRaisesRegex(
            ValueError, "metadata mismatch"
        ):
            self.validate()

    def test_missing_stored_file(self):
        self.ready()
        self.stored_file().unlink()

        with self.assertRaisesRegex(
            ValueError, "unavailable"
        ):
            self.validate()

    def test_same_size_file_tampering(self):
        self.ready()

        path = self.stored_file()
        data = bytearray(path.read_bytes())
        data[-1] ^= 1
        path.write_bytes(data)

        with self.assertRaisesRegex(
            ValueError, "integrity check failed"
        ):
            self.validate()

    def test_replacement_requires_acceptance(self):
        self.ready()
        self.reopen()
        self.upload(color="black")

        submit_application(EMAIL, self.path)
        self.revision += 1

        with self.assertRaisesRegex(
            ValueError, "Accepted credential required"
        ):
            self.validate()

    def test_unchanged_documents_survive_resubmission(self):
        self.ready()
        before = self.validate()

        self.reopen()
        submit_application(EMAIL, self.path)
        self.revision += 1

        self.assertEqual(self.validate(), before)

    def test_replacement_subsequently_accepted(self):
        self.ready()
        before = self.document()["sha256"]

        self.reopen()
        self.upload(color="black")

        submit_application(EMAIL, self.path)
        self.revision += 1

        review = self.review()

        self.assertNotEqual(review["sha256"], before)

        result = {
            row["document_type"]: row
            for row in self.validate()
        }

        self.assertEqual(
            result[KIND]["sha256"],
            review["sha256"],
        )

        self.assertEqual(
            result[KIND]["acceptance_event_id"],
            review["event_id"],
        )

    def test_other_provider_audit_cannot_qualify(self):
        self.ready()

        other_email = "other@example.invalid"

        save_application(
            other_email,
            "no",
            "CA",
            database_path=self.path,
        )

        with closing(connect(self.path)) as db:
            other_id = db.execute("""
                SELECT verification_id
                FROM provider_verifications
                WHERE account_email = ?
            """, (other_email,)).fetchone()[0]

        self.execute("""
            UPDATE verification_review_events
            SET verification_id = ?
            WHERE verification_id = ?
              AND document_type = ?
        """, (other_id, self.vid, KIND))

        with self.assertRaisesRegex(
            ValueError, "acceptance audit required"
        ):
            self.validate()

    def test_active_transaction_required(self):
        self.ready()

        with closing(connect(self.path)) as db:
            application = db.execute("""
                SELECT *
                FROM provider_verifications
                WHERE verification_id = ?
            """, (self.vid,)).fetchone()

            with self.assertRaisesRegex(
                ValueError, "active database transaction"
            ):
                validate_credential_eligibility(
                    db,
                    application,
                    self.storage,
                )

    def test_invalid_submission_revision(self):
        self.ready()

        self.execute("""
            UPDATE provider_verifications
            SET submission_revision = 0
        """)

        with self.assertRaisesRegex(
            ValueError, "valid application submission revision"
        ):
            self.validate()

    def test_unsupported_state(self):
        self.ready()

        self.execute("""
            UPDATE provider_verifications
            SET state_code = 'NV'
        """)

        with self.assertRaisesRegex(
            ValueError, "requirements are not configured"
        ):
            self.validate()

    def test_nonpending_application(self):
        self.ready()
        self.reopen()

        with self.assertRaisesRegex(
            ValueError, "pending review"
        ):
            self.validate()

    def test_wrong_verification_path(self):
        self.ready()

        self.execute("""
            UPDATE provider_verifications
            SET court_listed = 'yes'
        """)

        with self.assertRaisesRegex(
            ValueError, "not using manual credential review"
        ):
            self.validate()

    def test_validation_does_not_approve_or_publish(self):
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


if __name__ == "__main__":
    unittest.main()
