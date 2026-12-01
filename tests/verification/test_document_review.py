"""Tests for administrative credential review decisions."""

import sqlite3
import tempfile
import unittest

from contextlib import closing
from io import BytesIO
from pathlib import Path

from PIL import Image

from backend.registration.database import connect, initialize
from backend.registration.profiles import save_profile
from backend.verification.applications import save_application
from backend.verification.documents import save_document
from backend.verification.document_review import review_document


class DocumentReviewTests(unittest.TestCase):

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)

        self.root = Path(temp.name)
        self.path = self.root / "registration.db"
        self.storage = self.root / "credentials"
        self.email = "provider@example.invalid"

        initialize(self.path)

        save_profile(
            self.email,
            {
                "first_name": "Example",
                "last_name": "Provider",
                "state_code": "CA",
                "provider_type": "individual",
            },
            database_path=self.path,
        )

        save_application(
            self.email,
            "no",
            "CA",
            database_path=self.path,
        )

        self.upload("white")

        document = self.document()

        self.verification_id = document["verification_id"]
        self.document_id = document["document_id"]
        self.sha256 = document["sha256"]

        self.set_status("pending")

    def upload(self, color):
        output = BytesIO()

        Image.new("RGB", (20, 20), color).save(
            output,
            format="PNG",
        )

        save_document(
            self.email,
            "professional_training",
            output.getvalue(),
            database_path=self.path,
            storage_path=self.storage,
        )

    def set_status(self, status):
        with closing(connect(self.path)) as db, db:
            db.execute("""
                UPDATE provider_verifications
                SET status = ?, submission_revision = 1
                WHERE account_email = ?
            """, (status, self.email))

    def document(self):
        with closing(connect(self.path)) as db:
            return dict(db.execute("""
                SELECT *
                FROM verification_documents
            """).fetchone())

    def application_status(self):
        with closing(connect(self.path)) as db:
            return db.execute("""
                SELECT status
                FROM provider_verifications
                WHERE account_email = ?
            """, (self.email,)).fetchone()[0]

    def events(self):
        with closing(connect(self.path)) as db:
            return [
                dict(row)
                for row in db.execute("""
                    SELECT *
                    FROM verification_review_events
                    ORDER BY event_id
                """).fetchall()
            ]

    def review(self, **changes):
        values = {
            "expected_submission_revision": 1,
            "verification_id": self.verification_id,
            "document_id": self.document_id,
            "expected_sha256": self.sha256,
            "decision": "accepted",
            "reviewed_by": "administrator",
            "database_path": self.path,
            **changes,
        }

        return review_document(**values)

    def test_accept_document(self):
        result = self.review()

        self.assertEqual(result["status"], "accepted")
        self.assertEqual(self.document()["status"], "accepted")
        self.assertEqual(result["reviewed_by"], "administrator")
        self.assertIsNotNone(result["reviewed_at"])

    def test_acceptance_audit_event(self):
        result = self.review()

        events = self.events()

        self.assertEqual(len(events), 1)

        event = events[0]

        self.assertEqual(event["event_id"], result["event_id"])
        self.assertEqual(event["action"], "document_accepted")
        self.assertEqual(event["previous_status"], "pending")
        self.assertEqual(event["new_status"], "accepted")
        self.assertEqual(event["document_sha256"], self.sha256)

    def test_reject_document(self):
        result = self.review(
            decision="rejected",
            notes="Certificate has expired.",
        )

        self.assertEqual(result["status"], "rejected")
        self.assertEqual(
            result["review_notes"],
            "Certificate has expired.",
        )

        self.assertEqual(
            self.events()[0]["action"],
            "document_rejected",
        )

    def test_rejection_requires_reason(self):
        with self.assertRaises(ValueError):
            self.review(decision="rejected")

        self.assertEqual(self.document()["status"], "pending")
        self.assertEqual(self.events(), [])

    def test_reviewer_required(self):
        for reviewer in ("", "   ", None):
            with self.subTest(reviewer=reviewer):
                with self.assertRaises(ValueError):
                    self.review(reviewed_by=reviewer)

        self.assertEqual(self.document()["status"], "pending")
        self.assertEqual(self.events(), [])

    def test_invalid_decision(self):
        with self.assertRaises(ValueError):
            self.review(decision="approved")

        self.assertEqual(self.events(), [])

    def test_invalid_hash(self):
        for digest in (None, "", "invalid", "z" * 64):
            with self.subTest(digest=digest):
                with self.assertRaises(ValueError):
                    self.review(expected_sha256=digest)

        self.assertEqual(self.events(), [])

    def test_mismatched_hash(self):
        with self.assertRaisesRegex(ValueError, "changed"):
            self.review(expected_sha256="0" * 64)

        self.assertEqual(self.document()["status"], "pending")
        self.assertEqual(self.events(), [])

    def test_unknown_application(self):
        with self.assertRaises(ValueError):
            self.review(verification_id=-1)

        self.assertEqual(self.events(), [])

    def test_unknown_document(self):
        with self.assertRaises(ValueError):
            self.review(document_id=-1)

        self.assertEqual(self.events(), [])

    def test_other_application_document_rejected(self):
        other_email = "other@example.invalid"

        save_profile(
            other_email,
            {
                "first_name": "Other",
                "last_name": "Provider",
                "state_code": "CA",
                "provider_type": "individual",
            },
            database_path=self.path,
        )

        save_application(
            other_email,
            "no",
            "CA",
            database_path=self.path,
        )

        with closing(connect(self.path)) as db, db:
            db.execute("""
                UPDATE provider_verifications
                SET status = 'pending', submission_revision = 1
                WHERE account_email = ?
            """, (other_email,))

            other_id = db.execute("""
                SELECT verification_id
                FROM provider_verifications
                WHERE account_email = ?
            """, (other_email,)).fetchone()[0]

        with self.assertRaises(ValueError):
            self.review(verification_id=other_id)

        self.assertEqual(self.events(), [])

    def test_nonreviewable_applications(self):
        for status in (
            "draft",
            "additional_information_required",
            "rejected",
        ):
            with self.subTest(status=status):
                self.set_status(status)

                with self.assertRaises(ValueError):
                    self.review()

        self.assertEqual(self.document()["status"], "pending")
        self.assertEqual(self.events(), [])

    def test_reject_after_approval(self):
        self.review()
        self.set_status("approved")

        with closing(connect(self.path)) as db, db:
            db.execute("""
                UPDATE registrations
                SET status = 'active'
                WHERE account_email = ?
            """, (self.email,))

        self.review(
            decision="rejected",
            notes="Credential no longer valid.",
        )

        self.assertEqual(self.document()["status"], "rejected")
        self.assertEqual(self.application_status(), "revoked")

        with closing(connect(self.path)) as db:
            status = db.execute("""
                SELECT status FROM registrations
                WHERE account_email = ?
            """, (self.email,)).fetchone()[0]

        self.assertEqual(status, "hidden")

        self.assertEqual(
            [event["action"] for event in self.events()],
            [
                "document_accepted",
                "document_rejected",
                "approval_revoked",
            ],
        )

        self.review(decision="accepted")

        self.assertEqual(self.document()["status"], "accepted")
        self.assertEqual(self.application_status(), "revoked")
        self.assertEqual(len(self.events()), 4)

    def test_deleted_profile_rejected(self):
        with closing(connect(self.path)) as db, db:
            db.execute("""
                UPDATE registrations
                SET status = 'deleted'
                WHERE account_email = ?
            """, (self.email,))

        with self.assertRaises(ValueError):
            self.review()

        self.assertEqual(self.events(), [])

    def test_duplicate_decision_rejected(self):
        self.review()

        with self.assertRaises(ValueError):
            self.review()

        self.assertEqual(len(self.events()), 1)

    def test_reconsideration_preserves_history(self):
        self.review()

        self.review(
            decision="rejected",
            notes="Additional review identified an issue.",
        )

        self.review(
            decision="accepted",
            notes="Issue independently resolved.",
        )

        events = self.events()

        self.assertEqual(len(events), 3)

        self.assertEqual(
            [event["new_status"] for event in events],
            ["accepted", "rejected", "accepted"],
        )

    def test_replacement_invalidates_previous_hash(self):
        self.set_status("additional_information_required")

        self.upload("blue")

        self.set_status("pending")

        with self.assertRaisesRegex(ValueError, "changed"):
            self.review()

        self.assertEqual(self.document()["status"], "pending")
        self.assertEqual(self.events(), [])

        replacement_hash = self.document()["sha256"]

        result = self.review(
            expected_sha256=replacement_hash,
        )

        self.assertEqual(result["status"], "accepted")
        self.assertEqual(
            self.events()[0]["document_sha256"],
            replacement_hash,
        )

    def test_transaction_rollback(self):
        with closing(connect(self.path)) as db, db:
            db.execute("""
                CREATE TRIGGER simulate_review_failure
                BEFORE UPDATE ON verification_documents
                BEGIN
                    SELECT RAISE(
                        ABORT,
                        'Simulated credential update failure'
                    );
                END
            """)

        with self.assertRaises(sqlite3.IntegrityError):
            self.review()

        self.assertEqual(self.document()["status"], "pending")
        self.assertEqual(self.events(), [])

    def test_review_does_not_approve_application(self):
        self.review()

        self.assertEqual(
            self.application_status(),
            "pending",
        )

    def test_review_does_not_publish_profile(self):
        self.review()

        with closing(connect(self.path)) as db:
            status = db.execute("""
                SELECT status
                FROM registrations
                WHERE account_email = ?
            """, (self.email,)).fetchone()[0]

        self.assertEqual(status, "hidden")

    def test_private_storage_key_not_returned(self):
        result = self.review()

        self.assertNotIn("storage_key", result)
        self.assertNotIn("data", result)


if __name__ == "__main__":
    unittest.main()
