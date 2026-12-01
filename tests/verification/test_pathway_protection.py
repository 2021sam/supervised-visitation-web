"""Tests for protecting credentials against pathway changes."""

import tempfile
import unittest

from contextlib import closing
from io import BytesIO
from pathlib import Path

from PIL import Image

from backend.registration.database import (
    connect,
    initialize as initialize_registration,
)
from backend.verification.database import initialize
from backend.verification.applications import (
    get_application,
    save_application,
)
from backend.verification.documents import (
    list_documents,
    save_document,
)


class PathwayProtectionTests(unittest.TestCase):

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)

        root = Path(temp.name)

        self.database_path = root / "registration.db"
        self.storage_path = root / "credentials"
        self.email = "provider@example.invalid"

        initialize_registration(self.database_path)
        initialize(self.database_path)

        output = BytesIO()
        Image.new("RGB", (100, 100), "white").save(
            output,
            format="PNG",
        )
        self.document = output.getvalue()

    def save(self, pathway="no", state="CA", email=None):
        return save_application(
            email or self.email,
            pathway,
            state,
            database_path=self.database_path,
        )

    def upload(self):
        return save_document(
            self.email,
            "professional_training",
            self.document,
            database_path=self.database_path,
            storage_path=self.storage_path,
        )

    def application(self):
        return get_application(
            self.email,
            self.database_path,
        )

    def documents(self):
        return list_documents(
            self.email,
            self.database_path,
        )

    def test_change_path_before_upload(self):
        self.save()

        result = self.save(pathway="yes")

        self.assertEqual(result["court_listed"], "yes")

    def test_change_state_before_upload(self):
        self.save()

        result = self.save(state="OR")

        self.assertEqual(result["state_code"], "OR")

    def test_change_to_court_path_after_upload_rejected(self):
        self.save()
        self.upload()

        with self.assertRaisesRegex(
            ValueError,
            "Contact us before changing",
        ):
            self.save(pathway="yes")

    def test_change_to_unsure_after_upload_rejected(self):
        self.save()
        self.upload()

        with self.assertRaisesRegex(
            ValueError,
            "Contact us before changing",
        ):
            self.save(pathway="unsure")

    def test_change_state_after_upload_rejected(self):
        self.save()
        self.upload()

        with self.assertRaisesRegex(
            ValueError,
            "Contact us before changing",
        ):
            self.save(state="OR")

    def test_unchanged_selection_allowed(self):
        self.save()
        self.upload()

        result = self.save()

        self.assertEqual(result["court_listed"], "no")
        self.assertEqual(result["state_code"], "CA")
        self.assertEqual(len(self.documents()), 1)

    def test_rejected_change_preserves_application(self):
        self.save()
        self.upload()

        original = self.application()

        with self.assertRaises(ValueError):
            self.save(pathway="yes")

        self.assertEqual(self.application(), original)

    def test_rejected_change_preserves_documents(self):
        self.save()
        self.upload()

        original_documents = self.documents()

        original_files = {
            path.name: path.read_bytes()
            for path in self.storage_path.iterdir()
        }

        with self.assertRaises(ValueError):
            self.save(state="OR")

        self.assertEqual(
            self.documents(),
            original_documents,
        )

        current_files = {
            path.name: path.read_bytes()
            for path in self.storage_path.iterdir()
        }

        self.assertEqual(current_files, original_files)

    def test_additional_information_status_protected(self):
        self.save()
        self.upload()

        with closing(connect(self.database_path)) as db, db:
            db.execute("""
                UPDATE provider_verifications
                SET status = 'additional_information_required'
                WHERE account_email = ?
            """, (self.email,))

        with self.assertRaisesRegex(
            ValueError,
            "Contact us before changing",
        ):
            self.save(state="OR")

    def test_replacement_remains_allowed(self):
        self.save()
        self.upload()
        self.upload()

        self.assertEqual(len(self.documents()), 1)
        self.assertEqual(
            len(list(self.storage_path.iterdir())),
            1,
        )

    def test_other_account_not_affected(self):
        self.save()
        self.upload()

        other = "other@example.invalid"

        self.save(email=other)

        result = self.save(
            pathway="yes",
            email=other,
        )

        self.assertEqual(result["court_listed"], "yes")
        self.assertEqual(
            self.application()["court_listed"],
            "no",
        )
        self.assertEqual(len(self.documents()), 1)


if __name__ == "__main__":
    unittest.main()
