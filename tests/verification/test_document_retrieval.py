"""Tests for private administrative credential retrieval."""

import hashlib
import os
import stat
import tempfile
import unittest

from contextlib import closing
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from backend.registration.database import connect, initialize
from backend.verification.applications import save_application
from backend.verification.documents import save_document
from backend.verification.document_retrieval import retrieve_document
from backend.verification.document_export import export_document


class DocumentRetrievalTests(unittest.TestCase):

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)

        self.root = Path(temp.name)
        self.path = self.root / "registration.db"
        self.storage = self.root / "credentials"
        self.email = "provider@example.invalid"

        initialize(self.path)

        save_application(
            self.email,
            "no",
            "CA",
            database_path=self.path,
        )

        self.original = self.make_image("white")

        self.upload(self.original)

        with closing(connect(self.path)) as db:
            row = db.execute("""
                SELECT *
                FROM verification_documents
            """).fetchone()

        self.verification_id = row["verification_id"]
        self.document_id = row["document_id"]
        self.storage_key = row["storage_key"]
        self.file = self.storage / self.storage_key

    def make_image(self, color):
        output = BytesIO()

        Image.new("RGB", (20, 20), color).save(
            output,
            format="PNG",
        )

        return output.getvalue()

    def upload(self, data):
        return save_document(
            self.email,
            "professional_training",
            data,
            database_path=self.path,
            storage_path=self.storage,
        )

    def retrieve(self, verification_id=None, document_id=None):
        return retrieve_document(
            self.verification_id
            if verification_id is None
            else verification_id,
            self.document_id
            if document_id is None
            else document_id,
            database_path=self.path,
            storage_path=self.storage,
        )


    def export(self, **overrides):
        arguments = {
            "verification_id": self.verification_id,
            "document_id": self.document_id,
            "database_path": self.path,
            "storage_path": self.storage,
            "export_path": self.root / "review-exports",
        }

        arguments.update(overrides)

        return export_document(**arguments)

    def test_export_original_bytes(self):
        result = self.export()
        exported = Path(result["export_path"])

        self.assertEqual(
            exported.read_bytes(),
            self.original,
        )

        self.assertEqual(exported.suffix, ".png")

        self.assertEqual(
            result["sha256"],
            hashlib.sha256(self.original).hexdigest(),
        )

    def test_export_private_permissions(self):
        result = self.export()
        exported = Path(result["export_path"])

        self.assertEqual(
            stat.S_IMODE(exported.stat().st_mode),
            0o600,
        )

        self.assertEqual(
            stat.S_IMODE(exported.parent.stat().st_mode),
            0o700,
        )

    def test_export_metadata_only(self):
        result = self.export()

        self.assertNotIn("data", result)
        self.assertNotIn("storage_key", result)

        self.assertEqual(
            result["verification_id"],
            self.verification_id,
        )

        self.assertEqual(
            result["document_id"],
            self.document_id,
        )

        self.assertEqual(result["status"], "pending")

    def test_export_unique_filenames(self):
        first = Path(self.export()["export_path"])
        second = Path(self.export()["export_path"])

        self.assertNotEqual(first, second)
        self.assertEqual(first.read_bytes(), self.original)
        self.assertEqual(second.read_bytes(), self.original)

    def test_export_never_overwrites_existing_file(self):
        with patch(
            "backend.verification.document_export.uuid4"
        ) as identifier:
            identifier.return_value.hex = "a" * 32

            first = Path(self.export()["export_path"])

            with self.assertRaises(FileExistsError):
                self.export()

        self.assertEqual(
            first.read_bytes(),
            self.original,
        )

    def test_export_insecure_directory_rejected(self):
        directory = self.root / "insecure-exports"
        directory.mkdir()
        directory.chmod(0o755)

        with self.assertRaisesRegex(
            ValueError,
            "0700 permissions",
        ):
            self.export(export_path=directory)

        self.assertEqual(list(directory.iterdir()), [])

        self.assertEqual(
            stat.S_IMODE(directory.stat().st_mode),
            0o755,
        )

    def test_export_symbolic_link_directory_rejected(self):
        target = self.root / "target"
        target.mkdir(mode=0o700)
        target.chmod(0o700)

        link = self.root / "linked-exports"
        link.symlink_to(target, target_is_directory=True)

        with self.assertRaises(OSError):
            self.export(export_path=link)

        self.assertEqual(list(target.iterdir()), [])

    def test_export_symbolic_link_file_rejected(self):
        directory = self.root / "review-exports"
        directory.mkdir(mode=0o700)
        directory.chmod(0o700)

        target = self.root / "protected.txt"
        target.write_bytes(b"protected")

        filename = (
            f"credential-{self.verification_id}-"
            f"{self.document_id}-{'a' * 32}.png"
        )

        link = directory / filename
        link.symlink_to(target)

        with patch(
            "backend.verification.document_export.uuid4"
        ) as identifier:
            identifier.return_value.hex = "a" * 32

            with self.assertRaises(OSError):
                self.export()

        self.assertEqual(
            target.read_bytes(),
            b"protected",
        )

        self.assertTrue(link.is_symlink())

    def test_export_tampered_document_rejected(self):
        modified = bytearray(self.original)
        modified[-1] ^= 1

        self.file.write_bytes(modified)

        with self.assertRaisesRegex(
            ValueError,
            "integrity",
        ):
            self.export()

        self.assertFalse(
            (self.root / "review-exports").exists()
        )

    def test_export_wrong_application_rejected(self):
        with self.assertRaisesRegex(
            ValueError,
            "not found",
        ):
            self.export(verification_id=-1)

        self.assertFalse(
            (self.root / "review-exports").exists()
        )

    def test_export_preserves_database_and_source(self):
        before = self.path.read_bytes()
        source_before = self.file.read_bytes()

        self.export()

        self.assertEqual(
            self.path.read_bytes(),
            before,
        )

        self.assertEqual(
            self.file.read_bytes(),
            source_before,
        )

    def test_export_failed_write_removes_partial_file(self):
        with patch(
            "backend.verification.document_export.os.fsync",
            side_effect=OSError("Simulated write failure"),
        ):
            with self.assertRaisesRegex(
                OSError,
                "Simulated write failure",
            ):
                self.export()

        directory = self.root / "review-exports"

        self.assertTrue(directory.is_dir())
        self.assertEqual(list(directory.iterdir()), [])

    def test_retrieve_original_document(self):
        result = self.retrieve()

        self.assertEqual(result["data"], self.original)
        self.assertEqual(result["content_type"], "image/png")
        self.assertEqual(result["size_bytes"], len(self.original))

    def test_document_metadata(self):
        result = self.retrieve()

        self.assertEqual(
            result["verification_id"],
            self.verification_id,
        )

        self.assertEqual(
            result["document_id"],
            self.document_id,
        )

        self.assertEqual(
            result["document_type"],
            "professional_training",
        )

        self.assertEqual(result["status"], "pending")

    def test_sha256_matches_original(self):
        self.assertEqual(
            self.retrieve()["sha256"],
            hashlib.sha256(self.original).hexdigest(),
        )

    def test_private_storage_key_not_returned(self):
        result = self.retrieve()

        self.assertNotIn("storage_key", result)
        self.assertNotIn("path", result)

    def test_unknown_application_rejected(self):
        with self.assertRaisesRegex(ValueError, "not found"):
            self.retrieve(verification_id=-1)

    def test_unknown_document_rejected(self):
        with self.assertRaisesRegex(ValueError, "not found"):
            self.retrieve(document_id=-1)

    def test_other_application_rejected(self):
        save_application(
            "other@example.invalid",
            "no",
            "CA",
            database_path=self.path,
        )

        with closing(connect(self.path)) as db:
            other_id = db.execute("""
                SELECT verification_id
                FROM provider_verifications
                WHERE account_email = ?
            """, ("other@example.invalid",)).fetchone()[0]

        with self.assertRaisesRegex(ValueError, "not found"):
            self.retrieve(verification_id=other_id)

    def test_missing_file_rejected(self):
        self.file.unlink()

        with self.assertRaisesRegex(ValueError, "unavailable"):
            self.retrieve()

    def test_truncated_file_rejected(self):
        self.file.write_bytes(self.original[:-1])

        with self.assertRaisesRegex(ValueError, "size mismatch"):
            self.retrieve()

    def test_enlarged_file_rejected(self):
        self.file.write_bytes(self.original + b"x")

        with self.assertRaisesRegex(ValueError, "size mismatch"):
            self.retrieve()

    def test_same_size_tampering_rejected(self):
        modified = bytearray(self.original)
        modified[-1] ^= 1

        self.file.write_bytes(modified)

        with self.assertRaisesRegex(ValueError, "integrity"):
            self.retrieve()

    def test_symbolic_link_rejected(self):
        target = self.root / "other.png"
        target.write_bytes(self.original)

        self.file.unlink()
        self.file.symlink_to(target)

        with self.assertRaises(ValueError):
            self.retrieve()

    def test_directory_rejected(self):
        self.file.unlink()
        self.file.mkdir()

        with self.assertRaises(ValueError):
            self.retrieve()

    def test_named_pipe_rejected(self):
        self.file.unlink()
        os.mkfifo(self.file, 0o600)

        with self.assertRaises(ValueError):
            self.retrieve()

    def test_invalid_storage_key_rejected(self):
        with closing(connect(self.path)) as db, db:
            db.execute("""
                UPDATE verification_documents
                SET storage_key = ?
                WHERE document_id = ?
            """, (
                "../outside.png",
                self.document_id,
            ))

        with self.assertRaisesRegex(ValueError, "storage key"):
            self.retrieve()

    def test_replacement_document_retrieved(self):
        replacement = self.make_image("blue")

        self.upload(replacement)

        result = self.retrieve()

        self.assertEqual(result["data"], replacement)

        self.assertEqual(
            result["sha256"],
            hashlib.sha256(replacement).hexdigest(),
        )

        self.assertFalse(self.file.exists())

    def test_retrieval_does_not_change_review_status(self):
        before = self.retrieve()
        after = self.retrieve()

        self.assertEqual(before, after)

        with closing(connect(self.path)) as db:
            count = db.execute("""
                SELECT COUNT(*)
                FROM verification_review_events
            """).fetchone()[0]

        self.assertEqual(count, 0)


if __name__ == "__main__":
    unittest.main()
