import tempfile
import unittest

from contextlib import closing
from io import BytesIO
from pathlib import Path

from PIL import Image

from backend.registration.database import connect
from backend.registration.database import initialize as initialize_registration
from backend.verification.database import initialize
from backend.verification.applications import save_application
from backend.verification.documents import (
    list_documents,
    save_document,
)


class CredentialDocumentTests(unittest.TestCase):

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)

        self.path = Path(temp.name) / "registration.db"
        self.storage = Path(temp.name) / "credentials"

        initialize_registration(self.path)
        initialize(self.path)

        self.email = "provider@example.invalid"
        self.document_type = "professional_training"

        output = BytesIO()
        Image.new("RGB", (100, 100), "white").save(
            output,
            format="PNG",
        )
        self.data = output.getvalue()

        self.application()

    def application(self, path="no", state="CA"):
        return save_application(
            self.email,
            path,
            state,
            database_path=self.path,
        )

    def upload(self, **changes):
        values = {
            "email": self.email,
            "document_type": self.document_type,
            "data": self.data,
            "database_path": self.path,
            "storage_path": self.storage,
            **changes,
        }

        return save_document(**values)

    def documents(self, email=None):
        return list_documents(
            email or self.email,
            self.path,
        )

    def test_initial_documents_empty(self):
        self.assertEqual(self.documents(), [])

    def test_save_document(self):
        result = self.upload()

        self.assertEqual(len(result), 1)
        self.assertEqual(
            result[0]["document_type"],
            self.document_type,
        )
        self.assertEqual(result[0]["status"], "pending")
        self.assertEqual(result[0]["content_type"], "image/png")

        self.assertEqual(
            len(list(self.storage.iterdir())),
            1,
        )

    def test_account_isolation(self):
        self.upload()

        self.assertEqual(
            self.documents("other@example.invalid"),
            [],
        )

    def test_private_metadata_not_disclosed(self):
        result = self.upload()[0]

        for field in (
            "storage_key",
            "sha256",
            "verification_id",
            "reviewed_by",
            "review_notes",
        ):
            self.assertNotIn(field, result)

    def test_application_required(self):
        with self.assertRaises(ValueError):
            self.upload(email="unknown@example.invalid")

    def test_invalid_document_type(self):
        with self.assertRaises(ValueError):
            self.upload(document_type="unknown")

    def test_government_id_not_accepted(self):
        with self.assertRaises(ValueError):
            self.upload(document_type="government_id")

    def test_invalid_file_rejected(self):
        with self.assertRaises(ValueError):
            self.upload(data=b"<html>Invalid</html>")

        self.assertEqual(self.documents(), [])

    def test_court_directory_path_rejected(self):
        self.application(path="yes")

        with self.assertRaises(ValueError):
            self.upload()

    def test_unsure_path_rejected(self):
        self.application(path="unsure")

        with self.assertRaises(ValueError):
            self.upload()

    def test_unknown_state_requires_review(self):
        self.application(state="OR")

        with self.assertRaises(ValueError):
            self.upload()

    def test_replace_document(self):
        self.upload()

        previous = set(self.storage.iterdir())

        self.upload()

        current = set(self.storage.iterdir())

        self.assertEqual(len(current), 1)
        self.assertTrue(previous.isdisjoint(current))
        self.assertEqual(len(self.documents()), 1)

    def test_replacement_resets_review_status(self):
        self.upload()

        with closing(connect(self.path)) as db, db:
            db.execute("""
                UPDATE verification_documents
                SET status = 'accepted',
                    reviewed_by = 'admin',
                    review_notes = 'Accepted',
                    reviewed_at = CURRENT_TIMESTAMP
            """)

        self.upload()

        with closing(connect(self.path)) as db:
            row = db.execute("""
                SELECT status, reviewed_by,
                       review_notes, reviewed_at
                FROM verification_documents
            """).fetchone()

        self.assertEqual(row["status"], "pending")
        self.assertIsNone(row["reviewed_by"])
        self.assertIsNone(row["review_notes"])
        self.assertIsNone(row["reviewed_at"])

    def test_locked_applications(self):
        for status in (
            "pending",
            "approved",
            "rejected",
            "revoked",
        ):
            with self.subTest(status=status):
                with closing(connect(self.path)) as db, db:
                    db.execute("""
                        UPDATE provider_verifications
                        SET status = ?
                    """, (status,))

                with self.assertRaises(ValueError):
                    self.upload()

    def test_additional_information_allows_upload(self):
        with closing(connect(self.path)) as db, db:
            db.execute("""
                UPDATE provider_verifications
                SET status = 'additional_information_required'
            """)

        self.assertEqual(len(self.upload()), 1)

    def test_multiple_credential_categories(self):
        self.upload()
        self.upload(document_type="trustline_registration")

        self.assertEqual(len(self.documents()), 2)
        self.assertEqual(len(list(self.storage.iterdir())), 2)


if __name__ == "__main__":
    unittest.main()
