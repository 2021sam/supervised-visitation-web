"""Tests for administrative application review decisions."""

import sqlite3
import tempfile
import unittest

from contextlib import closing
from pathlib import Path

from backend.registration.database import connect, initialize
from backend.registration.profiles import save_profile
from backend.verification.applications import save_application
from backend.verification.application_review import review_application


class ApplicationReviewTests(unittest.TestCase):

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)

        self.path = Path(temp.name) / "registration.db"
        self.email = "provider@example.invalid"

        initialize(self.path)

        self.verification_id = self.create_application(
            self.email
        )

    def create_application(self, email):
        save_profile(
            email,
            {
                "first_name": "Example",
                "last_name": "Provider",
                "state_code": "CA",
                "provider_type": "individual",
            },
            database_path=self.path,
        )

        save_application(
            email,
            "yes",
            "CA",
            database_path=self.path,
        )

        with closing(connect(self.path)) as db, db:
            db.execute("""
                UPDATE provider_verifications
                SET status = 'pending',
                    submission_revision = 1,
                    submitted_at = CURRENT_TIMESTAMP
                WHERE account_email = ?
            """, (email,))

            return db.execute("""
                SELECT verification_id
                FROM provider_verifications
                WHERE account_email = ?
            """, (email,)).fetchone()[0]

    def application(self, verification_id=None):
        if verification_id is None:
            verification_id = self.verification_id

        with closing(connect(self.path)) as db:
            return dict(db.execute("""
                SELECT *
                FROM provider_verifications
                WHERE verification_id = ?
            """, (verification_id,)).fetchone())

    def set_status(self, status):
        with closing(connect(self.path)) as db, db:
            db.execute("""
                UPDATE provider_verifications
                SET status = ?
                WHERE verification_id = ?
            """, (status, self.verification_id))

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
            "decision": "additional_information_required",
            "reviewed_by": "administrator",
            "notes": "Additional credentials required.",
            "database_path": self.path,
            **changes,
        }

        return review_application(**values)

    def test_request_additional_information(self):
        result = self.review()

        self.assertEqual(
            result["status"],
            "additional_information_required",
        )

        self.assertEqual(
            self.application()["status"],
            "additional_information_required",
        )

    def test_reject_application(self):
        result = self.review(
            decision="rejected",
            notes="Professional eligibility not established.",
        )

        self.assertEqual(result["status"], "rejected")
        self.assertEqual(
            self.application()["status"],
            "rejected",
        )

    def test_additional_information_audit_event(self):
        result = self.review()

        events = self.events()

        self.assertEqual(len(events), 1)
        self.assertEqual(
            events[0]["event_id"],
            result["event_id"],
        )
        self.assertEqual(
            events[0]["action"],
            "additional_information_requested",
        )
        self.assertEqual(
            events[0]["previous_status"],
            "pending",
        )
        self.assertEqual(
            events[0]["new_status"],
            "additional_information_required",
        )

    def test_rejection_audit_event(self):
        self.review(decision="rejected")

        event = self.events()[0]

        self.assertEqual(
            event["action"],
            "application_rejected",
        )
        self.assertEqual(event["new_status"], "rejected")

    def test_reviewer_and_notes_normalized(self):
        result = self.review(
            reviewed_by="  administrator  ",
            notes="  Additional information needed.  ",
        )

        self.assertEqual(
            result["reviewed_by"],
            "administrator",
        )
        self.assertEqual(
            result["review_notes"],
            "Additional information needed.",
        )
        self.assertEqual(
            self.events()[0]["notes"],
            result["review_notes"],
        )

    def test_review_timestamp_recorded(self):
        result = self.review()

        self.assertIsNotNone(result["reviewed_at"])
        self.assertIsNotNone(result["updated_at"])

    def test_reviewer_required(self):
        for reviewer in ("", "   ", None):
            with self.subTest(reviewer=reviewer):
                with self.assertRaises(ValueError):
                    self.review(reviewed_by=reviewer)

        self.assertEqual(self.application()["status"], "pending")
        self.assertEqual(self.events(), [])

    def test_explanation_required(self):
        for decision in (
            "additional_information_required",
            "rejected",
        ):
            for notes in ("", "   ", None):
                with self.subTest(decision=decision, notes=notes):
                    with self.assertRaises(ValueError):
                        self.review(
                            decision=decision,
                            notes=notes,
                        )

        self.assertEqual(self.application()["status"], "pending")
        self.assertEqual(self.events(), [])

    def test_invalid_notes_type(self):
        with self.assertRaises(ValueError):
            self.review(notes=123)

        self.assertEqual(self.events(), [])

    def test_unknown_application(self):
        with self.assertRaises(ValueError):
            self.review(verification_id=-1)

        self.assertEqual(self.events(), [])

    def test_unsupported_decision(self):
        with self.assertRaises(ValueError):
            self.review(decision="invalid")

        self.assertEqual(self.events(), [])

    def test_premature_approval_blocked(self):
        with self.assertRaises(ValueError):
            self.review(decision="approved")

        self.assertEqual(self.application()["status"], "pending")
        self.assertEqual(self.events(), [])

    def test_premature_revocation_blocked(self):
        self.set_status("approved")

        with self.assertRaises(ValueError):
            self.review(decision="revoked")

        self.assertEqual(self.application()["status"], "approved")
        self.assertEqual(self.events(), [])

    def test_only_pending_applications_reviewable(self):
        statuses = (
            "draft",
            "approved",
            "additional_information_required",
            "rejected",
            "revoked",
        )

        for status in statuses:
            self.set_status(status)

            for decision in (
                "additional_information_required",
                "rejected",
            ):
                with self.subTest(
                    status=status,
                    decision=decision,
                ):
                    with self.assertRaises(ValueError):
                        self.review(decision=decision)

                    self.assertEqual(
                        self.application()["status"],
                        status,
                    )

        self.assertEqual(self.events(), [])

    def test_duplicate_decision_rejected(self):
        self.review()

        with self.assertRaises(ValueError):
            self.review()

        self.assertEqual(len(self.events()), 1)

    def test_review_history_preserved(self):
        self.review()

        # Simulate a subsequent application submission.
        self.set_status("pending")

        self.review(
            decision="rejected",
            notes="Eligibility could not be established.",
        )

        events = self.events()

        self.assertEqual(len(events), 2)

        self.assertEqual(
            [event["action"] for event in events],
            [
                "additional_information_requested",
                "application_rejected",
            ],
        )

    def test_application_isolation(self):
        other_id = self.create_application(
            "other@example.invalid"
        )

        self.review()

        self.assertEqual(
            self.application(other_id)["status"],
            "pending",
        )

        self.assertEqual(
            self.events()[0]["verification_id"],
            self.verification_id,
        )

    def test_transaction_rollback(self):
        with closing(connect(self.path)) as db, db:
            db.execute("""
                CREATE TRIGGER simulate_application_review_failure
                BEFORE UPDATE ON provider_verifications
                BEGIN
                    SELECT RAISE(
                        ABORT,
                        'Simulated application update failure'
                    );
                END
            """)

        with self.assertRaises(sqlite3.IntegrityError):
            self.review()

        self.assertEqual(self.application()["status"], "pending")
        self.assertEqual(self.events(), [])

    def test_review_does_not_publish_profile(self):
        self.review()

        with closing(connect(self.path)) as db:
            status = db.execute("""
                SELECT status
                FROM registrations
                WHERE account_email = ?
            """, (self.email,)).fetchone()[0]

        self.assertEqual(status, "hidden")

    def test_review_does_not_create_approval(self):
        self.review()

        application = self.application()

        self.assertIsNone(application["approved_at"])
        self.assertIsNone(application["expires_at"])
        self.assertIsNone(application["verification_method"])
        self.assertIsNone(application["verified_source_url"])


if __name__ == "__main__":
    unittest.main()
