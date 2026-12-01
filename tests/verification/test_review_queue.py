"""Tests for administrative verification review queries."""

import tempfile
import unittest

from contextlib import closing
from pathlib import Path

from backend.registration.database import connect, initialize
from backend.registration.profiles import save_profile
from backend.verification.applications import save_application
from backend.verification.audit import record_review_event
from backend.verification.qualifications import (
    record_qualification_check,
    list_qualification_checks,
    latest_qualification_checks,
)
from backend.verification.review_queue import (
    list_applications,
    get_review_details,
)


class ReviewQueueTests(unittest.TestCase):

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)

        self.path = Path(temp.name) / "registration.db"

        initialize(self.path)

    def create_application(
        self,
        email="provider@example.invalid",
        status="pending",
        submitted_at="2026-11-30 12:00:00",
        profile=True,
    ):
        if profile:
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
            "no",
            "CA",
            database_path=self.path,
        )

        with closing(connect(self.path)) as db, db:
            db.execute("""
                UPDATE provider_verifications
                SET status = ?,
                    submission_revision = 1,
                    submitted_at = ?
                WHERE account_email = ?
            """, (status, submitted_at, email))

            return db.execute("""
                SELECT verification_id
                FROM provider_verifications
                WHERE account_email = ?
            """, (email,)).fetchone()["verification_id"]

    def queue(self, status="pending"):
        return list_applications(
            status=status,
            database_path=self.path,
        )

    def details(self, verification_id):
        return get_review_details(
            verification_id,
            database_path=self.path,
        )

    def add_document(
        self,
        verification_id,
        document_type="professional_training",
        status="pending",
    ):
        with closing(connect(self.path)) as db, db:
            db.execute("""
                INSERT INTO verification_documents (
                    verification_id,
                    document_type,
                    storage_key,
                    content_type,
                    size_bytes,
                    sha256,
                    status
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                verification_id,
                document_type,
                f"{verification_id}-{document_type}",
                "application/pdf",
                100,
                "a" * 64,
                status,
            ))

    def test_empty_queue(self):
        self.assertEqual(self.queue(), [])

    def test_pending_queue(self):
        verification_id = self.create_application()

        rows = self.queue()

        self.assertEqual(len(rows), 1)
        self.assertEqual(
            rows[0]["verification_id"],
            verification_id,
        )
        self.assertEqual(rows[0]["first_name"], "Example")
        self.assertEqual(rows[0]["status"], "pending")

    def test_status_filtering(self):
        statuses = (
            "draft",
            "pending",
            "approved",
            "additional_information_required",
            "rejected",
            "revoked",
        )

        for status in statuses:
            self.create_application(
                email=f"{status}@example.invalid",
                status=status,
            )

        for status in statuses:
            with self.subTest(status=status):
                rows = self.queue(status)

                self.assertEqual(len(rows), 1)
                self.assertEqual(rows[0]["status"], status)

    def test_invalid_status(self):
        with self.assertRaises(ValueError):
            self.queue("invalid")

    def test_oldest_application_first(self):
        newer = self.create_application(
            email="newer@example.invalid",
            submitted_at="2026-11-30 12:00:00",
        )

        older = self.create_application(
            email="older@example.invalid",
            submitted_at="2026-11-29 12:00:00",
        )

        self.assertEqual(
            [row["verification_id"] for row in self.queue()],
            [older, newer],
        )

    def test_equal_timestamps_ordered_by_id(self):
        first = self.create_application(
            email="first@example.invalid",
        )

        second = self.create_application(
            email="second@example.invalid",
        )

        self.assertEqual(
            [row["verification_id"] for row in self.queue()],
            [first, second],
        )

    def test_deleted_profile_excluded(self):
        self.create_application()

        with closing(connect(self.path)) as db, db:
            db.execute("""
                UPDATE registrations
                SET status = 'deleted'
            """)

        self.assertEqual(self.queue(), [])

    def test_application_without_profile(self):
        verification_id = self.create_application(
            profile=False,
        )

        details = self.details(verification_id)

        self.assertIsNone(details["profile"])

    def test_document_counts(self):
        verification_id = self.create_application()

        self.add_document(
            verification_id,
            "professional_training",
            "accepted",
        )

        self.add_document(
            verification_id,
            "trustline_registration",
            "pending",
        )

        self.add_document(
            verification_id,
            "mandated_reporter_training",
            "rejected",
        )

        row = self.queue()[0]

        self.assertEqual(row["document_count"], 3)
        self.assertEqual(row["accepted_document_count"], 1)

    def test_application_details(self):
        verification_id = self.create_application()

        details = self.details(verification_id)

        self.assertEqual(
            details["application"]["verification_id"],
            verification_id,
        )

        self.assertEqual(
            details["profile"]["first_name"],
            "Example",
        )

        self.assertEqual(details["documents"], [])
        self.assertEqual(details["court_evidence"], [])
        self.assertEqual(details["identity_checks"], [])
        self.assertIsNone(details["latest_identity_check"])
        self.assertEqual(
            details["profile"]["account_email"],
            "provider@example.invalid",
        )
        self.assertEqual(details["review_events"], [])

    def test_storage_key_not_disclosed(self):
        verification_id = self.create_application()

        self.add_document(verification_id)

        document = self.details(
            verification_id
        )["documents"][0]

        self.assertNotIn("storage_key", document)
        self.assertEqual(document["sha256"], "a" * 64)

    def test_review_history(self):
        verification_id = self.create_application()

        with closing(connect(self.path)) as db, db:
            db.execute("BEGIN IMMEDIATE")

            record_review_event(
                db,
                verification_id,
                "additional_information_requested",
                "pending",
                "additional_information_required",
                "administrator",
                "Additional credentials required.",
            )

        events = self.details(
            verification_id
        )["review_events"]

        self.assertEqual(len(events), 1)

        self.assertEqual(
            events[0]["reviewed_by"],
            "administrator",
        )

        self.assertEqual(
            events[0]["action"],
            "additional_information_requested",
        )

    def test_unknown_application(self):
        self.assertIsNone(self.details(-1))

    def test_application_document_isolation(self):
        first = self.create_application(
            email="first@example.invalid",
        )

        second = self.create_application(
            email="second@example.invalid",
        )

        self.add_document(first)

        self.assertEqual(
            len(self.details(first)["documents"]),
            1,
        )

        self.assertEqual(
            self.details(second)["documents"],
            [],
        )

    def test_queries_do_not_modify_application(self):
        verification_id = self.create_application()

        before = self.details(verification_id)

        self.queue()
        self.details(verification_id)
        self.queue()

        after = self.details(verification_id)

        self.assertEqual(before, after)


    def add_court_evidence(
        self,
        verification_id,
        digest="a" * 64,
    ):
        with closing(connect(self.path)) as db, db:
            cursor = db.execute("""
                INSERT INTO verification_court_evidence (
                    verification_id,
                    court_name,
                    state_code,
                    county,
                    source_url,
                    content_sha256,
                    listed_name,
                    listed_email,
                    extraction_method,
                    reviewed_by,
                    review_notes
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                verification_id,
                "Example Superior Court",
                "CA",
                "Example County",
                "https://court.example.invalid/providers.pdf",
                digest,
                "Example Provider",
                "provider@example.invalid",
                "docling",
                "administrator",
                "Official directory reviewed.",
            ))

            return cursor.lastrowid

    def test_court_evidence_details(self):
        verification_id = self.create_application()

        evidence_id = self.add_court_evidence(
            verification_id,
        )

        details = self.details(verification_id)
        rows = details["court_evidence"]

        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["evidence_id"], evidence_id)
        self.assertEqual(rows[0]["content_sha256"], "a" * 64)
        self.assertEqual(rows[0]["reviewed_by"], "administrator")
        self.assertEqual(rows[0]["extraction_method"], "docling")
        self.assertTrue(rows[0]["confirmed_at"])

    def test_historical_court_evidence_order(self):
        verification_id = self.create_application()

        first = self.add_court_evidence(
            verification_id,
            "a" * 64,
        )

        second = self.add_court_evidence(
            verification_id,
            "b" * 64,
        )

        rows = self.details(
            verification_id,
        )["court_evidence"]

        self.assertEqual(
            [row["evidence_id"] for row in rows],
            [first, second],
        )

    def test_court_evidence_application_isolation(self):
        first = self.create_application(
            email="first@example.invalid",
        )

        second = self.create_application(
            email="second@example.invalid",
        )

        self.add_court_evidence(first)

        self.assertEqual(
            len(self.details(first)["court_evidence"]),
            1,
        )

        self.assertEqual(
            self.details(second)["court_evidence"],
            [],
        )

    def test_court_evidence_queries_are_read_only(self):
        verification_id = self.create_application()

        self.add_court_evidence(verification_id)

        before = self.details(verification_id)

        self.queue()
        self.details(verification_id)

        after = self.details(verification_id)

        self.assertEqual(before, after)


    def add_identity_check(
        self,
        verification_id,
        status="verified",
    ):
        with closing(connect(self.path)) as db, db:
            cursor = db.execute("""
                INSERT INTO verification_identity_checks (
                    verification_id,
                    method,
                    status,
                    verified_first_name,
                    verified_last_name,
                    reviewed_by,
                    review_notes
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                verification_id,
                "manual_video",
                status,
                "Example" if status == "verified" else None,
                "Provider" if status == "verified" else None,
                "administrator",
                "Manual identity review completed.",
            ))

            return cursor.lastrowid

    def test_identity_check_details(self):
        verification_id = self.create_application()

        check_id = self.add_identity_check(
            verification_id,
        )

        details = self.details(verification_id)
        checks = details["identity_checks"]

        self.assertEqual(len(checks), 1)
        self.assertEqual(
            checks[0]["identity_check_id"],
            check_id,
        )

        self.assertEqual(checks[0]["status"], "verified")
        self.assertEqual(checks[0]["method"], "manual_video")
        self.assertEqual(checks[0]["reviewed_by"], "administrator")
        self.assertTrue(checks[0]["checked_at"])

        self.assertEqual(
            details["latest_identity_check"],
            checks[0],
        )

    def test_identity_history_order(self):
        verification_id = self.create_application()

        first = self.add_identity_check(
            verification_id,
            "inconclusive",
        )

        second = self.add_identity_check(
            verification_id,
            "verified",
        )

        checks = self.details(
            verification_id,
        )["identity_checks"]

        self.assertEqual(
            [row["identity_check_id"] for row in checks],
            [first, second],
        )

    def test_latest_failed_identity_check(self):
        verification_id = self.create_application()

        self.add_identity_check(
            verification_id,
            "verified",
        )

        failed = self.add_identity_check(
            verification_id,
            "failed",
        )

        details = self.details(verification_id)

        self.assertEqual(
            details["latest_identity_check"]["identity_check_id"],
            failed,
        )

        self.assertEqual(
            details["latest_identity_check"]["status"],
            "failed",
        )

        self.assertEqual(
            len(details["identity_checks"]),
            2,
        )

    def test_latest_inconclusive_identity_check(self):
        verification_id = self.create_application()

        self.add_identity_check(
            verification_id,
            "verified",
        )

        self.add_identity_check(
            verification_id,
            "inconclusive",
        )

        self.assertEqual(
            self.details(
                verification_id,
            )["latest_identity_check"]["status"],
            "inconclusive",
        )

    def test_identity_checks_application_isolation(self):
        first = self.create_application(
            email="first@example.invalid",
        )

        second = self.create_application(
            email="second@example.invalid",
        )

        self.add_identity_check(first)

        self.assertEqual(
            len(self.details(first)["identity_checks"]),
            1,
        )

        details = self.details(second)

        self.assertEqual(details["identity_checks"], [])
        self.assertIsNone(details["latest_identity_check"])

    def test_identity_queries_are_read_only(self):
        verification_id = self.create_application()

        self.add_identity_check(verification_id)

        before = self.details(verification_id)

        self.queue()
        self.details(verification_id)

        after = self.details(verification_id)

        self.assertEqual(before, after)


    def add_qualification_check(
        self,
        verification_id,
        qualification_type="trustline_registration",
        status="confirmed",
    ):
        return record_qualification_check(
            verification_id,
            expected_submission_revision=1,
            qualification_type=qualification_type,
            status=status,
            reviewed_by="administrator",
            review_notes="Qualification independently reviewed.",
            evidence_reference="Example supporting evidence",
            database_path=self.path,
        )

    def test_empty_qualification_history(self):
        vid = self.create_application()
        details = self.details(vid)

        self.assertEqual(
            details["qualification_checks"], [],
        )
        self.assertEqual(
            details["latest_qualification_checks"], {},
        )

    def test_qualification_check_details(self):
        vid = self.create_application()
        check = self.add_qualification_check(vid)

        details = self.details(vid)

        self.assertEqual(
            details["qualification_checks"], [check],
        )
        self.assertEqual(
            details["latest_qualification_checks"],
            {"trustline_registration": check},
        )

    def test_qualification_history_order(self):
        vid = self.create_application()

        first = self.add_qualification_check(vid)
        second = self.add_qualification_check(
            vid, status="failed",
        )
        third = self.add_qualification_check(vid)

        self.assertEqual(
            self.details(vid)["qualification_checks"],
            [first, second, third],
        )

    def test_latest_failed_qualification(self):
        vid = self.create_application()

        self.add_qualification_check(vid)

        failed = self.add_qualification_check(
            vid, status="failed",
        )

        self.assertEqual(
            self.details(vid)["latest_qualification_checks"][
                "trustline_registration"
            ],
            failed,
        )

    def test_latest_inconclusive_qualification(self):
        vid = self.create_application()

        self.add_qualification_check(vid)

        latest = self.add_qualification_check(
            vid, status="inconclusive",
        )

        self.assertEqual(
            self.details(vid)["latest_qualification_checks"][
                "trustline_registration"
            ],
            latest,
        )

    def test_independent_qualification_decisions(self):
        vid = self.create_application()

        training = self.add_qualification_check(
            vid, qualification_type="professional_training",
        )

        self.add_qualification_check(vid)

        failed = self.add_qualification_check(
            vid, status="failed",
        )

        self.assertEqual(
            self.details(vid)["latest_qualification_checks"],
            {
                "professional_training": training,
                "trustline_registration": failed,
            },
        )

    def test_qualification_application_isolation(self):
        first = self.create_application(
            email="first@example.invalid",
        )
        second = self.create_application(
            email="second@example.invalid",
        )

        self.add_qualification_check(first)

        self.assertEqual(
            len(self.details(first)["qualification_checks"]),
            1,
        )
        self.assertEqual(
            self.details(second)["qualification_checks"],
            [],
        )
        self.assertEqual(
            self.details(second)["latest_qualification_checks"],
            {},
        )

    def test_qualification_service_consistency(self):
        vid = self.create_application()

        self.add_qualification_check(vid)
        self.add_qualification_check(
            vid, status="failed",
        )

        details = self.details(vid)

        self.assertEqual(
            details["qualification_checks"],
            list_qualification_checks(vid, self.path),
        )
        self.assertEqual(
            details["latest_qualification_checks"],
            latest_qualification_checks(vid, self.path),
        )

    def test_qualification_queries_are_read_only(self):
        vid = self.create_application()
        self.add_qualification_check(vid)

        before = self.details(vid)

        self.queue()
        self.details(vid)

        after = self.details(vid)

        self.assertEqual(before, after)
        self.assertEqual(
            after["application"]["status"], "pending",
        )
        self.assertIsNone(
            after["application"]["approved_at"],
        )
        self.assertEqual(
            after["profile"]["status"], "hidden",
        )


if __name__ == "__main__":
    unittest.main()
