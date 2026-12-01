"""Integration tests for atomic professional approval."""

import json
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
from backend.verification.submission import submit_application
from backend.verification.application_review import review_application
from backend.verification.application_approval import approve_application
from backend.verification.identity import record_identity_check
from backend.verification.court_evidence import record_court_evidence
from backend.verification.qualifications import record_qualification_check
from backend.verification.documents import save_document
from backend.verification.document_review import review_document
from backend.verification.requirements import (
    CALIFORNIA_DOCUMENTS,
    required_qualifications,
)


EMAIL = "provider@example.invalid"
SOURCE_URL = "https://court.example.invalid/providers.pdf"


class ApplicationApprovalTests(unittest.TestCase):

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

    def execute(self, sql, parameters=()):
        with closing(connect(self.path)) as db, db:
            db.execute(sql, parameters)

    def rows(self, sql, parameters=()):
        with closing(connect(self.path)) as db:
            return [
                dict(row)
                for row in db.execute(sql, parameters)
            ]

    def prepare(self, method="court_directory"):
        self.method = method

        save_application(
            EMAIL,
            "yes" if method == "court_directory" else "no",
            "CA",
            database_path=self.path,
        )

        if method == "credential_review":
            for kind in CALIFORNIA_DOCUMENTS:
                output = BytesIO()

                Image.new("RGB", (20, 20), "white").save(
                    output,
                    format="PNG",
                )

                save_document(
                    EMAIL,
                    kind,
                    output.getvalue(),
                    database_path=self.path,
                    storage_path=self.storage,
                )

        submit_application(EMAIL, self.path)

        self.vid = self.rows("""
            SELECT verification_id
            FROM provider_verifications
            WHERE account_email = ?
        """, (EMAIL,))[0]["verification_id"]

    def identity(self):
        return record_identity_check(
            self.vid,
            expected_submission_revision=self.revision,
            status="verified",
            verified_first_name="Example",
            verified_last_name="Provider",
            reviewed_by="administrator",
            review_notes="Identity confirmed.",
            database_path=self.path,
        )

    def court(self):
        return record_court_evidence(
            self.vid,
            expected_submission_revision=self.revision,
            court_name="Example Superior Court",
            state_code="CA",
            county="Contra Costa",
            source_url=SOURCE_URL,
            authorized_host="court.example.invalid",
            content_sha256="a" * 64,
            listed_name="Example Provider",
            listed_email=EMAIL,
            extraction_method="docling",
            reviewed_by="administrator",
            review_notes="Official directory confirmed.",
            database_path=self.path,
        )

    def qualification(self, kind, status="confirmed"):
        return record_qualification_check(
            self.vid,
            expected_submission_revision=self.revision,
            qualification_type=kind,
            status=status,
            evidence_reference="Example supporting evidence",
            reviewed_by="administrator",
            review_notes="Qualification reviewed.",
            database_path=self.path,
        )

    def qualifications(self):
        return {
            kind: self.qualification(kind)
            for kind in required_qualifications(
                "CA",
                self.method,
                "individual",
            )
        }

    def documents(self):
        return self.rows("""
            SELECT *
            FROM verification_documents
            WHERE verification_id = ?
        """, (self.vid,))

    def accept_documents(self):
        for document in self.documents():
            review_document(
                self.vid,
                document["document_id"],
                document["sha256"],
                "accepted",
                "administrator",
                expected_submission_revision=self.revision,
                notes="Credential reviewed.",
                database_path=self.path,
            )

    def ready(self, method="court_directory"):
        self.prepare(method)
        self.identity()
        self.qualifications()

        if method == "court_directory":
            self.court()
        else:
            self.accept_documents()

    def approve(self, revision=1, **overrides):
        arguments = {
            "expected_submission_revision": revision,
            "verification_method": self.method,
            "reviewed_by": "administrator",
            "notes": "All requirements satisfied.",
            "database_path": self.path,
            "storage_path": self.storage,
        }

        arguments.update(overrides)

        return approve_application(
            self.vid,
            **arguments,
        )

    def application(self):
        return self.rows("""
            SELECT *
            FROM provider_verifications
            WHERE verification_id = ?
        """, (self.vid,))[0]

    def approvals(self):
        return self.rows("""
            SELECT *
            FROM verification_approvals
            WHERE verification_id = ?
        """, (self.vid,))

    def approval_events(self):
        return self.rows("""
            SELECT *
            FROM verification_review_events
            WHERE verification_id = ?
              AND action = 'application_approved'
        """, (self.vid,))

    def assert_not_approved(self):
        application = self.application()

        self.assertEqual(application["status"], "pending")
        self.assertIsNone(application["approved_at"])
        self.assertEqual(self.approvals(), [])
        self.assertEqual(self.approval_events(), [])

    def test_court_directory_approval(self):
        self.ready()

        result = self.approve()

        self.assertEqual(result["status"], "approved")
        self.assertEqual(result["verified_source_url"], SOURCE_URL)
        self.assertIsNotNone(result["court_evidence_id"])
        self.assertEqual(result["credential_evidence"], [])
        self.assertEqual(self.application()["status"], "approved")

    def test_manual_credential_approval(self):
        self.ready("credential_review")

        result = self.approve()

        self.assertEqual(result["status"], "approved")
        self.assertIsNone(result["court_evidence_id"])
        self.assertIsNone(result["verified_source_url"])
        self.assertEqual(len(result["credential_evidence"]), 4)

    def test_permanent_evidence_snapshot(self):
        self.ready("credential_review")

        result = self.approve()
        approval = self.approvals()[0]

        self.assertEqual(
            approval["approval_id"],
            result["approval_id"],
        )

        self.assertEqual(
            approval["identity_check_id"],
            result["identity_check_id"],
        )

        self.assertEqual(
            json.loads(approval["qualification_evidence_json"]),
            result["qualification_evidence"],
        )

        self.assertEqual(
            json.loads(approval["credential_evidence_json"]),
            result["credential_evidence"],
        )

        self.assertEqual(
            approval["approval_event_id"],
            result["event_id"],
        )

    def test_approval_audit_and_timestamp(self):
        self.ready()

        result = self.approve()
        event = self.approval_events()[0]
        application = self.application()

        self.assertEqual(event["previous_status"], "pending")
        self.assertEqual(event["new_status"], "approved")
        self.assertEqual(event["reviewed_by"], "administrator")

        self.assertEqual(
            event["created_at"],
            result["approved_at"],
        )

        self.assertEqual(
            application["approved_at"],
            event["created_at"],
        )

        self.assertEqual(
            application["reviewed_at"],
            event["created_at"],
        )

    def test_approval_does_not_publish(self):
        self.ready()
        self.approve()

        profile = self.rows("""
            SELECT status
            FROM registrations
            WHERE account_email = ?
        """, (EMAIL,))[0]

        self.assertEqual(profile["status"], "hidden")

    def test_missing_identity(self):
        self.prepare()
        self.court()
        self.qualifications()

        with self.assertRaises(ValueError):
            self.approve()

        self.assert_not_approved()

    def test_missing_court_evidence(self):
        self.prepare()
        self.identity()
        self.qualifications()

        with self.assertRaises(ValueError):
            self.approve()

        self.assert_not_approved()

    def test_missing_qualifications(self):
        self.prepare()
        self.identity()
        self.court()

        with self.assertRaises(ValueError):
            self.approve()

        self.assert_not_approved()

    def test_latest_failed_qualification(self):
        self.ready()
        self.qualification(
            "trustline_registration",
            status="failed",
        )

        with self.assertRaises(ValueError):
            self.approve()

        self.assert_not_approved()

    def test_expired_qualification(self):
        self.ready()

        self.execute("""
            UPDATE verification_qualification_checks
            SET valid_until = '2000-01-01'
            WHERE qualification_type = 'trustline_registration'
        """)

        with self.assertRaises(ValueError):
            self.approve()

        self.assert_not_approved()

    def test_pending_credentials(self):
        self.prepare("credential_review")
        self.identity()
        self.qualifications()

        with self.assertRaises(ValueError):
            self.approve()

        self.assert_not_approved()

    def test_missing_credential_audit(self):
        self.ready("credential_review")

        self.execute("""
            DELETE FROM verification_review_events
            WHERE document_type = 'professional_training'
        """)

        with self.assertRaisesRegex(
            ValueError, "acceptance audit required"
        ):
            self.approve()

        self.assert_not_approved()

    def test_modified_credential_file(self):
        self.ready("credential_review")

        document = self.documents()[0]
        path = self.storage / document["storage_key"]

        data = bytearray(path.read_bytes())
        data[-1] ^= 1
        path.write_bytes(data)

        with self.assertRaises(ValueError):
            self.approve()

        self.assert_not_approved()

    def test_missing_credential_file(self):
        self.ready("credential_review")

        document = self.documents()[0]
        (self.storage / document["storage_key"]).unlink()

        with self.assertRaises(ValueError):
            self.approve()

        self.assert_not_approved()

    def test_stale_expected_revision(self):
        self.ready()

        with self.assertRaisesRegex(
            ValueError, "submission revision has changed"
        ):
            self.approve(revision=2)

        self.assert_not_approved()

    def test_invalid_expected_revision(self):
        self.ready()

        for revision in (0, -1, True, None, "1"):
            with self.subTest(revision=revision):
                with self.assertRaises(ValueError):
                    self.approve(revision=revision)

        self.assert_not_approved()

    def test_resubmission_requires_current_evidence(self):
        self.ready()

        review_application(
            self.vid,
            "additional_information_required",
            "administrator",
            "Additional information required.",
            expected_submission_revision=self.revision,
            database_path=self.path,
        )

        submit_application(EMAIL, self.path)
        self.revision += 1

        with self.assertRaises(ValueError):
            self.approve(revision=1)

        with self.assertRaises(ValueError):
            self.approve(revision=2)

        self.assert_not_approved()

        self.identity()
        self.court()
        self.qualifications()

        result = self.approve(revision=2)

        self.assertEqual(result["submission_revision"], 2)

    def test_reapproval_after_document_rejection(self):
        self.ready("credential_review")
        first = self.approve()
        original = self.approvals()[0]

        document = self.documents()[0]

        def review(decision):
            return review_document(
                self.vid,
                document["document_id"],
                document["sha256"],
                decision,
                "administrator",
                expected_submission_revision=self.revision,
                notes="Credential reviewed again.",
                database_path=self.path,
            )

        self.execute("""
            UPDATE registrations SET status = 'active'
        """)

        review("rejected")

        self.assertEqual(
            self.application()["status"], "revoked"
        )

        with self.assertRaises(ValueError):
            self.approve()

        self.assertEqual(len(self.approvals()), 1)

        review("accepted")

        self.assertEqual(
            self.application()["status"], "revoked"
        )

        second = self.approve()

        self.assertEqual(second["status"], "approved")
        self.assertNotEqual(
            first["approval_id"], second["approval_id"]
        )

        approvals = self.approvals()

        self.assertEqual(len(approvals), 2)
        self.assertIn(original, approvals)

        self.assertEqual(
            second["submission_revision"],
            first["submission_revision"],
        )

        events = self.approval_events()

        self.assertEqual(len(events), 2)
        self.assertEqual(
            events[-1]["previous_status"], "revoked"
        )

        profile = self.rows("""
            SELECT status FROM registrations
        """)[0]

        self.assertEqual(profile["status"], "hidden")

    def test_approval_history_migration(self):
        self.ready()
        self.approve()

        original = self.approvals()

        with closing(connect(self.path)) as db, db:
            schema = db.execute("""
                SELECT sql FROM sqlite_master
                WHERE name = 'verification_approvals'
            """).fetchone()[0]

            marker = "    CHECK (" + chr(10) + "        ("

            self.assertIn(marker, schema)

            old_schema = schema.replace(
                marker,
                "    UNIQUE (verification_id, submission_revision),"
                + chr(10) + marker,
                1,
            )

            self.assertNotEqual(schema, old_schema)

            db.execute("BEGIN IMMEDIATE")

            db.execute("""
                ALTER TABLE verification_approvals
                RENAME TO approval_backup
            """)

            db.execute(old_schema)

            db.execute("""
                INSERT INTO verification_approvals
                SELECT * FROM approval_backup
            """)

            db.execute("DROP TABLE approval_backup")

        initialize(self.path)
        initialize(self.path)

        self.assertEqual(self.approvals(), original)

        with closing(connect(self.path)) as db:
            migrated_schema = db.execute("""
                SELECT sql FROM sqlite_master
                WHERE name = 'verification_approvals'
            """).fetchone()[0]

            self.assertNotIn(
                "UNIQUE (verification_id, submission_revision)",
                migrated_schema,
            )


        with closing(connect(self.path)) as db:
            self.assertEqual(
                db.execute("PRAGMA integrity_check").fetchone()[0],
                "ok",
            )
            self.assertEqual(
                db.execute("PRAGMA foreign_key_check").fetchall(),
                [],
            )

    def test_duplicate_approval(self):
        self.ready()
        self.approve()

        with self.assertRaises(ValueError):
            self.approve()

        self.assertEqual(len(self.approvals()), 1)
        self.assertEqual(len(self.approval_events()), 1)

    def test_wrong_verification_method(self):
        self.ready()

        with self.assertRaises(ValueError):
            self.approve(
                verification_method="credential_review"
            )

        self.assert_not_approved()

    def test_invalid_reviewer(self):
        self.ready()

        with self.assertRaises(ValueError):
            self.approve(reviewed_by=" ")

        self.assert_not_approved()

    def test_invalid_review_notes(self):
        self.ready()

        with self.assertRaises(ValueError):
            self.approve(notes=123)

        self.assert_not_approved()

    def test_unknown_application(self):
        self.ready()
        self.vid = 999999

        with self.assertRaisesRegex(
            ValueError, "application not found"
        ):
            self.approve()

    def test_approval_snapshot_failure_rolls_back(self):
        self.ready()

        self.execute("""
            CREATE TRIGGER block_approval_snapshot
            BEFORE INSERT ON verification_approvals
            BEGIN
                SELECT RAISE(ABORT, 'Simulated snapshot failure');
            END
        """)

        with self.assertRaises(sqlite3.IntegrityError):
            self.approve()

        self.assert_not_approved()

    def test_application_update_failure_rolls_back(self):
        self.ready()

        self.execute("""
            CREATE TRIGGER block_application_approval
            BEFORE UPDATE ON provider_verifications
            WHEN NEW.status = 'approved'
            BEGIN
                SELECT RAISE(ABORT, 'Simulated update failure');
            END
        """)

        with self.assertRaises(sqlite3.IntegrityError):
            self.approve()

        self.assert_not_approved()

    def test_database_integrity_after_approval(self):
        self.ready()
        self.approve()

        with closing(connect(self.path)) as db:
            self.assertEqual(
                db.execute(
                    "PRAGMA integrity_check"
                ).fetchone()[0],
                "ok",
            )

            self.assertEqual(
                db.execute(
                    "PRAGMA foreign_key_check"
                ).fetchall(),
                [],
            )


if __name__ == "__main__":
    unittest.main()
