import sqlite3
import tempfile
import unittest

from contextlib import closing
from pathlib import Path

from backend.registration.database import connect
from backend.registration.database import initialize as initialize_registration
from backend.verification.database import initialize
from backend.verification.requirements import required_documents


class DocumentSchemaTests(unittest.TestCase):

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)

        self.path = Path(temp.name) / "registration.db"

        initialize_registration(self.path)
        initialize(self.path)

        with closing(connect(self.path)) as db, db:
            result = db.execute("""
                INSERT INTO provider_verifications (
                    account_email,
                    court_listed,
                    state_code
                )
                VALUES (?, ?, ?)
            """, ("provider@example.invalid", "no", "CA"))

            self.verification_id = result.lastrowid

    def insert_document(self, db, **changes):
        values = {
            "verification_id": self.verification_id,
            "document_type": "professional_training",
            "storage_key": "test-document",
            "content_type": "application/pdf",
            "size_bytes": 1024,
            "sha256": "a" * 64,
            **changes,
        }

        return db.execute("""
            INSERT INTO verification_documents (
                verification_id,
                document_type,
                storage_key,
                content_type,
                size_bytes,
                sha256
            )
            VALUES (
                :verification_id,
                :document_type,
                :storage_key,
                :content_type,
                :size_bytes,
                :sha256
            )
        """, values)

    def test_default_review_status(self):
        with closing(connect(self.path)) as db, db:
            self.insert_document(db)

            row = db.execute("""
                SELECT status, reviewed_at
                FROM verification_documents
            """).fetchone()

            self.assertEqual(row["status"], "pending")
            self.assertIsNone(row["reviewed_at"])

    def test_document_requires_application(self):
        with closing(connect(self.path)) as db, db:
            with self.assertRaises(sqlite3.IntegrityError):
                self.insert_document(db, verification_id=999)

    def test_duplicate_document_type_rejected(self):
        with closing(connect(self.path)) as db, db:
            self.insert_document(db)

            with self.assertRaises(sqlite3.IntegrityError):
                self.insert_document(
                    db,
                    storage_key="another-document",
                )

    def test_unsupported_content_type(self):
        with closing(connect(self.path)) as db, db:
            with self.assertRaises(sqlite3.IntegrityError):
                self.insert_document(
                    db,
                    content_type="text/html",
                )

    def test_oversized_document_rejected(self):
        with closing(connect(self.path)) as db, db:
            with self.assertRaises(sqlite3.IntegrityError):
                self.insert_document(
                    db,
                    size_bytes=10485761,
                )

    def test_empty_document_rejected(self):
        with closing(connect(self.path)) as db, db:
            with self.assertRaises(sqlite3.IntegrityError):
                self.insert_document(db, size_bytes=0)

    def test_california_requirements(self):
        self.assertEqual(
            required_documents("CA"),
            (
                "qualifications_declaration",
                "trustline_registration",
                "mandated_reporter_training",
                "professional_training",
            ),
        )

    def test_unknown_state_requires_manual_review(self):
        self.assertIsNone(required_documents("OR"))
        self.assertIsNone(required_documents("NY"))


if __name__ == "__main__":
    unittest.main()
