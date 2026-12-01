"""HTTP integration tests for private credential uploads."""

import os
import tempfile
import unittest

from functools import partial
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from PIL import Image

from backend.main import app
from backend.auth.database import initialize as initialize_auth
from backend.auth.sessions import create_session, get_session_email
from backend.registration.database import initialize as initialize_registration
from backend.verification.database import initialize
from backend.verification.applications import save_application
from backend.verification.documents import list_documents, save_document
from backend.verification.storage import MAX_UPLOAD_BYTES


class CredentialDocumentAPITests(unittest.TestCase):

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)

        root = Path(temp.name)

        self.auth_path = root / "auth.db"
        self.registration_path = root / "registration.db"
        self.storage_path = root / "credentials"

        initialize_auth(self.auth_path)
        initialize_registration(self.registration_path)
        initialize(self.registration_path)

        self.origin = "https://directory.example.com"
        self.email = "provider@example.invalid"

        patches = (
            patch.dict(os.environ, {
                "AUTH_BASE_URL": self.origin,
                "AUTH_EMAIL_ENABLED": "0",
            }),
            patch(
                "backend.api.registration.get_session_email",
                partial(
                    get_session_email,
                    database_path=self.auth_path,
                ),
            ),
            patch(
                "backend.api.verification_documents.list_documents",
                partial(
                    list_documents,
                    database_path=self.registration_path,
                ),
            ),
            patch(
                "backend.api.verification_documents.save_document",
                partial(
                    save_document,
                    database_path=self.registration_path,
                    storage_path=self.storage_path,
                ),
            ),
        )

        for item in patches:
            item.start()
            self.addCleanup(item.stop)

        self.client = TestClient(app)
        self.addCleanup(self.client.close)

        self.path = "/api/verification/documents"
        self.document_type = "professional_training"

        output = BytesIO()
        Image.new("RGB", (100, 100), "white").save(
            output,
            format="PNG",
        )
        self.data = output.getvalue()

        self.sign_in(self.email)
        self.create_application(self.email)

    def sign_in(self, email):
        token = create_session(email, self.auth_path)
        self.client.cookies.set("sv_session", token)

    def create_application(self, email, pathway="no", state="CA"):
        save_application(
            email,
            pathway,
            state,
            database_path=self.registration_path,
        )

    def upload(
        self,
        document_type=None,
        data=None,
        origin=True,
    ):
        headers = {
            "Content-Type": "application/octet-stream",
        }

        if origin:
            headers["Origin"] = self.origin

        return self.client.put(
            f"{self.path}/{document_type or self.document_type}",
            content=self.data if data is None else data,
            headers=headers,
        )

    def test_get_requires_authentication(self):
        self.client.cookies.clear()

        response = self.client.get(self.path)

        self.assertEqual(response.status_code, 401)

    def test_upload_requires_authentication(self):
        self.client.cookies.clear()

        self.assertEqual(self.upload().status_code, 401)

    def test_empty_document_list(self):
        response = self.client.get(self.path)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"documents": []})

    def test_upload_and_retrieve(self):
        response = self.upload()

        self.assertEqual(response.status_code, 200)

        documents = response.json()["documents"]

        self.assertEqual(len(documents), 1)
        self.assertEqual(
            documents[0]["document_type"],
            self.document_type,
        )
        self.assertEqual(documents[0]["status"], "pending")

        retrieved = self.client.get(self.path)

        self.assertEqual(
            retrieved.json()["documents"],
            documents,
        )

    def test_private_storage(self):
        self.assertEqual(self.upload().status_code, 200)

        files = list(self.storage_path.iterdir())

        self.assertEqual(len(files), 1)
        self.assertEqual(files[0].read_bytes(), self.data)

    def test_private_metadata_not_returned(self):
        response = self.upload()

        self.assertEqual(response.status_code, 200)

        document = response.json()["documents"][0]

        for field in (
            "storage_key",
            "sha256",
            "verification_id",
            "reviewed_by",
            "review_notes",
        ):
            self.assertNotIn(field, document)

    def test_account_isolation(self):
        self.assertEqual(self.upload().status_code, 200)

        other = "other@example.invalid"

        self.sign_in(other)
        self.create_application(other)

        response = self.client.get(self.path)

        self.assertEqual(response.json(), {"documents": []})

        self.assertEqual(self.upload().status_code, 200)

        self.sign_in(self.email)

        response = self.client.get(self.path)

        self.assertEqual(len(response.json()["documents"]), 1)
        self.assertEqual(len(list(self.storage_path.iterdir())), 2)

    def test_origin_required(self):
        response = self.upload(origin=False)

        self.assertEqual(response.status_code, 403)

    def test_empty_upload_rejected(self):
        response = self.upload(data=b"")

        self.assertEqual(response.status_code, 422)

    def test_oversized_upload_rejected(self):
        response = self.upload(
            data=b"x" * (MAX_UPLOAD_BYTES + 1),
        )

        self.assertEqual(response.status_code, 413)

    def test_invalid_file_rejected(self):
        response = self.upload(data=b"<html>Invalid</html>")

        self.assertEqual(response.status_code, 422)

    def test_invalid_document_type_rejected(self):
        response = self.upload(document_type="unknown")

        self.assertEqual(response.status_code, 422)

    def test_government_id_rejected(self):
        response = self.upload(document_type="government_id")

        self.assertEqual(response.status_code, 422)

    def test_application_required(self):
        self.sign_in("new@example.invalid")

        self.assertEqual(self.upload().status_code, 422)

    def test_court_directory_path_rejected(self):
        self.create_application(self.email, pathway="yes")

        self.assertEqual(self.upload().status_code, 422)

    def test_replace_document(self):
        self.assertEqual(self.upload().status_code, 200)

        previous = set(self.storage_path.iterdir())

        self.assertEqual(self.upload().status_code, 200)

        current = set(self.storage_path.iterdir())

        self.assertEqual(len(current), 1)
        self.assertTrue(previous.isdisjoint(current))

    def test_get_no_cache(self):
        response = self.client.get(self.path)

        self.assertEqual(
            response.headers.get("Cache-Control"),
            "no-store",
        )

    def test_upload_no_cache(self):
        response = self.upload()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.headers.get("Cache-Control"),
            "no-store",
        )


if __name__ == "__main__":
    unittest.main()
