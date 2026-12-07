"""Tests for public legal document access."""

import unittest

from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.main import app
from backend.legal.documents import DOCUMENTS
from backend.legal.agreements import current_agreement
from backend.administration.database import initialize, connect
from backend.settings.business import DEFAULT_SETTINGS, save_settings


class LegalDocumentTests(unittest.TestCase):

    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)

        self.database = Path(directory.name) / "admin.db"
        initialize(self.database)

        connection = patch(
            "backend.legal.documents.connect",
            side_effect=lambda: connect(self.database),
        )
        connection.start()
        self.addCleanup(connection.stop)

        rendering_connection = patch(
            "backend.legal.rendering.connect",
            side_effect=lambda: connect(self.database),
        )
        rendering_connection.start()
        self.addCleanup(rendering_connection.stop)


        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def test_public_documents(self):
        for name in DOCUMENTS:
            with self.subTest(document=name):
                response = self.client.get(f"/api/legal/{name}")

                self.assertEqual(response.status_code, 200)
                self.assertIn("Sammy Portillo", response.text)
                self.assertIn("Zyxe", response.text)
                self.assertIn("Sole Proprietorship", response.text)
                self.assertNotIn("{{", response.text)
                self.assertEqual(
                    response.headers["cache-control"],
                    "no-store",
                )

    def test_contact_change_does_not_change_agreement(self):
        with closing(connect(self.database)) as db, db:
            original = current_agreement(db)

            save_settings(db, {
                **DEFAULT_SETTINGS,
                "contact_email": "new-contact@example.com",
            })

            db.commit()
            revised = current_agreement(db)

        self.assertEqual(original, revised)

        for name in DOCUMENTS:
            if name == "supervisor-agreement":
                continue

            response = self.client.get(f"/api/legal/{name}")

            self.assertIn(
                "new-contact@example.com",
                response.text,
            )
            self.assertNotIn(
                DEFAULT_SETTINGS["contact_email"],
                response.text,
            )

    def test_legal_entity_change_updates_agreement(self):
        with closing(connect(self.database)) as db, db:
            original = current_agreement(db)

            save_settings(db, {
                **DEFAULT_SETTINGS,
                "business_name": "Example LLC",
                "legal_operator": "Example LLC",
                "business_structure": "LLC",
            })

            db.commit()
            revised = current_agreement(db)

        self.assertNotEqual(
            original["sha256"],
            revised["sha256"],
        )

        for name in DOCUMENTS:
            response = self.client.get(f"/api/legal/{name}")

            self.assertIn("Example LLC", response.text)
            self.assertNotIn("Sammy Portillo", response.text)

    def test_public_agreement_matches_acceptance_document(self):
        with closing(connect(self.database)) as db:
            agreement = current_agreement(db)

        response = self.client.get(
            "/api/legal/supervisor-agreement"
        )

        self.assertEqual(response.text, agreement["text"])

    def test_unknown_document(self):
        response = self.client.get("/api/legal/unknown")
        self.assertEqual(response.status_code, 404)

    def test_private_files_not_accessible(self):
        response = self.client.get("/api/legal/.env")
        self.assertEqual(response.status_code, 404)


if __name__ == "__main__":
    unittest.main()
