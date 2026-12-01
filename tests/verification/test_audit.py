"""Tests for administrative verification audit events."""

import sqlite3
import tempfile
import unittest

from pathlib import Path

from backend.registration.database import connect, initialize
from backend.verification.applications import save_application
from backend.verification.audit import record_review_event


class AuditTests(unittest.TestCase):

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)

        self.path = Path(temp.name) / "registration.db"
        self.email = "provider@example.invalid"
        self.sha256 = "a" * 64

        initialize(self.path)

        save_application(
            self.email,
            "yes",
            "CA",
            database_path=self.path,
        )

        self.db = connect(self.path)
        self.addCleanup(self.db.close)

        self.verification_id = self.db.execute("""
            SELECT verification_id
            FROM provider_verifications
            WHERE account_email = ?
        """, (self.email,)).fetchone()["verification_id"]

    def record(self, **changes):
        values = {
            "verification_id": self.verification_id,
            "action": "application_approved",
            "previous_status": "pending",
            "new_status": "approved",
            "reviewed_by": "administrator",
            **changes,
        }

        return record_review_event(self.db, **values)

    def events(self):
        return self.db.execute("""
            SELECT *
            FROM verification_review_events
            ORDER BY event_id
        """).fetchall()

    def test_approval_event(self):
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            event_id = self.record()

        event = self.events()[0]

        self.assertEqual(event["event_id"], event_id)
        self.assertEqual(event["action"], "application_approved")
        self.assertEqual(event["previous_status"], "pending")
        self.assertEqual(event["new_status"], "approved")
        self.assertEqual(event["reviewed_by"], "administrator")
        self.assertIsNotNone(event["created_at"])

    def test_application_transitions(self):
        transitions = (
            ("additional_information_requested",
             "pending", "additional_information_required"),
            ("application_rejected", "pending", "rejected"),
            ("approval_revoked", "approved", "revoked"),
        )

        with self.db:
            self.db.execute("BEGIN IMMEDIATE")

            for action, previous, new in transitions:
                self.record(
                    action=action,
                    previous_status=previous,
                    new_status=new,
                    notes="Administrative review reason",
                )

        self.assertEqual(len(self.events()), 3)

    def test_document_acceptance(self):
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")

            self.record(
                action="document_accepted",
                previous_status="pending",
                new_status="accepted",
                document_type="professional_training",
                document_sha256=self.sha256,
            )

        event = self.events()[0]

        self.assertEqual(event["document_sha256"], self.sha256)
        self.assertEqual(
            event["document_type"],
            "professional_training",
        )

    def test_document_rejection(self):
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")

            self.record(
                action="document_rejected",
                previous_status="pending",
                new_status="rejected",
                document_type="professional_training",
                document_sha256=self.sha256,
                notes="Certificate has expired.",
            )

        self.assertEqual(
            self.events()[0]["notes"],
            "Certificate has expired.",
        )

    def test_transaction_required(self):
        with self.assertRaises(ValueError):
            self.record()

        self.assertEqual(len(self.events()), 0)

    def test_reviewer_required(self):
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")

            for reviewer in ("", "   ", None):
                with self.subTest(reviewer=reviewer):
                    with self.assertRaises(ValueError):
                        self.record(reviewed_by=reviewer)

        self.assertEqual(len(self.events()), 0)

    def test_reviewer_and_notes_normalized(self):
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")

            self.record(
                reviewed_by="  administrator  ",
                notes="  Reviewed successfully.  ",
            )

        event = self.events()[0]

        self.assertEqual(event["reviewed_by"], "administrator")
        self.assertEqual(event["notes"], "Reviewed successfully.")

    def test_negative_decisions_require_reason(self):
        decisions = (
            {
                "action": "application_rejected",
                "previous_status": "pending",
                "new_status": "rejected",
            },
            {
                "action": "additional_information_requested",
                "previous_status": "pending",
                "new_status": "additional_information_required",
            },
            {
                "action": "approval_revoked",
                "previous_status": "approved",
                "new_status": "revoked",
            },
            {
                "action": "document_rejected",
                "previous_status": "pending",
                "new_status": "rejected",
                "document_type": "professional_training",
                "document_sha256": self.sha256,
            },
        )

        with self.db:
            self.db.execute("BEGIN IMMEDIATE")

            for decision in decisions:
                with self.subTest(action=decision["action"]):
                    with self.assertRaises(ValueError):
                        self.record(**decision)

        self.assertEqual(len(self.events()), 0)

    def test_invalid_application_transition(self):
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")

            with self.assertRaises(ValueError):
                self.record(previous_status="draft")

        self.assertEqual(len(self.events()), 0)

    def test_invalid_document_hash(self):
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")

            for digest in (None, "", "invalid", "z" * 64):
                with self.subTest(digest=digest):
                    with self.assertRaises(ValueError):
                        self.record(
                            action="document_accepted",
                            previous_status="pending",
                            new_status="accepted",
                            document_type="professional_training",
                            document_sha256=digest,
                        )

        self.assertEqual(len(self.events()), 0)

    def test_application_event_cannot_identify_document(self):
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")

            with self.assertRaises(ValueError):
                self.record(
                    document_type="professional_training",
                    document_sha256=self.sha256,
                )

        self.assertEqual(len(self.events()), 0)

    def test_unsupported_action(self):
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")

            with self.assertRaises(ValueError):
                self.record(action="unsupported_action")

        self.assertEqual(len(self.events()), 0)

    def test_unknown_application_rejected(self):
        with self.assertRaises(sqlite3.IntegrityError):
            with self.db:
                self.db.execute("BEGIN IMMEDIATE")
                self.record(verification_id=-1)

        self.assertEqual(len(self.events()), 0)

    def test_transaction_rollback(self):
        with self.assertRaises(RuntimeError):
            with self.db:
                self.db.execute("BEGIN IMMEDIATE")

                self.db.execute("""
                    UPDATE provider_verifications
                    SET status = 'approved'
                    WHERE verification_id = ?
                """, (self.verification_id,))

                self.record()

                raise RuntimeError("Simulated transaction failure")

        self.assertEqual(len(self.events()), 0)

        application = self.db.execute("""
            SELECT status
            FROM provider_verifications
            WHERE verification_id = ?
        """, (self.verification_id,)).fetchone()

        self.assertEqual(application["status"], "draft")

    def test_multiple_events_preserved(self):
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")

            self.record()

            self.record(
                action="approval_revoked",
                previous_status="approved",
                new_status="revoked",
                notes="Professional eligibility changed.",
            )

        events = self.events()

        self.assertEqual(len(events), 2)
        self.assertEqual(events[0]["new_status"], "approved")
        self.assertEqual(events[1]["new_status"], "revoked")
        self.assertLess(
            events[0]["event_id"],
            events[1]["event_id"],
        )


if __name__ == "__main__":
    unittest.main()
