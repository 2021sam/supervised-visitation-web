import hashlib
import stat
import tempfile
import unittest

from pathlib import Path

from backend.verification.storage import (
    MAX_UPLOAD_BYTES,
    document_path,
    remove_document,
    storage_root,
    store_document,
)


class PrivateStorageTests(unittest.TestCase):

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)

        self.root = Path(temp.name) / "credentials"
        self.data = b"Test credential document"

    def test_store_document(self):
        result = store_document(self.data, self.root)

        path = document_path(
            result["storage_key"],
            self.root,
        )

        self.assertEqual(path.read_bytes(), self.data)
        self.assertEqual(result["size_bytes"], len(self.data))

    def test_sha256_integrity(self):
        result = store_document(self.data, self.root)

        self.assertEqual(
            result["sha256"],
            hashlib.sha256(self.data).hexdigest(),
        )

    def test_private_directory_permissions(self):
        root = storage_root(self.root)

        self.assertEqual(
            stat.S_IMODE(root.stat().st_mode),
            0o700,
        )

    def test_private_file_permissions(self):
        result = store_document(self.data, self.root)

        path = document_path(
            result["storage_key"],
            self.root,
        )

        self.assertEqual(
            stat.S_IMODE(path.stat().st_mode),
            0o600,
        )

    def test_unique_storage_keys(self):
        first = store_document(self.data, self.root)
        second = store_document(self.data, self.root)

        self.assertNotEqual(
            first["storage_key"],
            second["storage_key"],
        )

    def test_empty_document_rejected(self):
        with self.assertRaises(ValueError):
            store_document(b"", self.root)

    def test_oversized_document_rejected(self):
        with self.assertRaises(ValueError):
            store_document(
                b"x" * (MAX_UPLOAD_BYTES + 1),
                self.root,
            )

    def test_invalid_data_rejected(self):
        with self.assertRaises(ValueError):
            store_document("not bytes", self.root)

    def test_path_traversal_rejected(self):
        for key in (
            "../secret",
            "../../etc/passwd",
            "/etc/passwd",
            "document.pdf",
            "",
        ):
            with self.subTest(key=key):
                with self.assertRaises(ValueError):
                    document_path(key, self.root)

    def test_remove_document(self):
        result = store_document(self.data, self.root)

        path = document_path(
            result["storage_key"],
            self.root,
        )

        remove_document(
            result["storage_key"],
            self.root,
        )

        self.assertFalse(path.exists())

    def test_remove_missing_document(self):
        remove_document("a" * 32, self.root)

    def test_symlink_directory_rejected(self):
        target = self.root.parent / "target"
        target.mkdir()
        self.root.symlink_to(target, target_is_directory=True)

        with self.assertRaises(ValueError):
            storage_root(self.root)


if __name__ == "__main__":
    unittest.main()
