"""Prevent legacy acquisition publication bypasses."""

import unittest

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from backend.importers.supervisors import (
    ROOT,
    SOURCE,
    DESTINATION,
    import_supervisors,
)


class LegacyImporterTests(unittest.TestCase):

    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)

        self.root = Path(directory.name)
        self.source = self.root / "registry.db"
        self.destination = self.root / "directory.db"

    def assert_import_blocked(self, **kwargs):
        with self.assertRaisesRegex(
            RuntimeError,
            "Direct acquisition publication is disabled",
        ):
            import_supervisors(**kwargs)

    def test_default_import_blocked(self):
        self.assert_import_blocked()

    def test_explicit_import_blocked(self):
        self.assert_import_blocked(
            source_path=self.source,
            destination_path=self.destination,
        )

    def test_private_acquisition_data_unchanged(self):
        original = b"Private acquisition test data"
        self.source.write_bytes(original)

        self.assert_import_blocked(
            source_path=self.source,
            destination_path=self.destination,
        )

        self.assertEqual(
            self.source.read_bytes(),
            original,
        )

    def test_public_directory_data_unchanged(self):
        original = b"Public directory test data"
        self.destination.write_bytes(original)

        self.assert_import_blocked(
            source_path=self.source,
            destination_path=self.destination,
        )

        self.assertEqual(
            self.destination.read_bytes(),
            original,
        )

    def test_missing_source_not_created(self):
        self.assert_import_blocked(
            source_path=self.source,
            destination_path=self.destination,
        )

        self.assertFalse(self.source.exists())

    def test_missing_destination_not_created(self):
        self.assert_import_blocked(
            source_path=self.source,
            destination_path=self.destination,
        )

        self.assertFalse(self.destination.exists())

    def test_no_sqlite_connection_opened(self):
        with patch("sqlite3.connect") as connect:
            self.assert_import_blocked(
                source_path=self.source,
                destination_path=self.destination,
            )

            connect.assert_not_called()

    def test_private_source_path_compatibility(self):
        self.assertEqual(
            SOURCE,
            ROOT.parent
            / "supervised-visitation"
            / "registry.db",
        )

    def test_public_destination_path_compatibility(self):
        self.assertEqual(
            DESTINATION,
            ROOT / "data" / "directory.db",
        )


if __name__ == "__main__":
    unittest.main()
