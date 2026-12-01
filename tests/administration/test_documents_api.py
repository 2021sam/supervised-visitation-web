"""Tests for private administrator credential endpoints."""

import os
import unittest
from unittest.mock import patch

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from backend.api.administrator_documents import router
from backend.administration.authorization import (
    require_administrator,
)


MODULE = "backend.api.administrator_documents"
ORIGIN = "https://supervisedvisitproviders.com"
EMAIL = "admin@example.invalid"
DIGEST = "a" * 64
URL = "/api/admin/applications/1/documents/2"


class AdministratorDocumentTests(unittest.TestCase):

    def setUp(self):
        app = FastAPI()
        app.include_router(router)

        app.dependency_overrides[
            require_administrator
        ] = lambda: EMAIL

        self.app = app
        self.client = TestClient(app, base_url=ORIGIN)
        self.addCleanup(self.client.close)

        environment = patch.dict(
            os.environ,
            {"AUTH_BASE_URL": ORIGIN},
        )
        environment.start()
        self.addCleanup(environment.stop)

        self.payload = {
            "decision": "accepted",
            "expected_sha256": DIGEST,
            "expected_submission_revision": 1,
        }

    def post_review(self, origin=ORIGIN):
        return self.client.post(
            URL + "/review",
            json=self.payload,
            headers={"Origin": origin},
        )

    def test_view_credential(self):
        document = {
            "data": b"%PDF-test",
            "content_type": "application/pdf",
            "sha256": DIGEST,
        }

        with patch(
            MODULE + ".retrieve_document",
            return_value=document,
        ) as service:
            response = self.client.get(URL)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, document["data"])
        self.assertEqual(
            response.headers["content-type"],
            "application/pdf",
        )
        self.assertIn(
            "no-store",
            response.headers["cache-control"],
        )
        self.assertEqual(
            response.headers["x-document-sha256"],
            DIGEST,
        )
        service.assert_called_once_with(1, 2)

    def test_missing_document(self):
        with patch(
            MODULE + ".retrieve_document",
            side_effect=ValueError("Not found"),
        ):
            response = self.client.get(URL)

        self.assertEqual(response.status_code, 404)

    def test_accept_credential(self):
        with patch(
            MODULE + ".review_document",
            return_value={"status": "accepted"},
        ) as service:
            response = self.post_review()

        self.assertEqual(response.status_code, 200)

        service.assert_called_once_with(
            1,
            2,
            DIGEST,
            "accepted",
            EMAIL,
            notes=None,
            expected_submission_revision=1,
        )

    def test_reject_credential(self):
        self.payload["decision"] = "rejected"
        self.payload["notes"] = "Certificate is expired."

        with patch(
            MODULE + ".review_document",
            return_value={"status": "rejected"},
        ) as service:
            response = self.post_review()

        self.assertEqual(response.status_code, 200)

        service.assert_called_once_with(
            1,
            2,
            DIGEST,
            "rejected",
            EMAIL,
            notes="Certificate is expired.",
            expected_submission_revision=1,
        )

    def test_rejection_requires_reason(self):
        self.payload["decision"] = "rejected"

        with patch(MODULE + ".review_document") as service:
            response = self.post_review()

        self.assertEqual(response.status_code, 422)
        service.assert_not_called()

    def test_external_origin_denied(self):
        with patch(MODULE + ".review_document") as service:
            response = self.post_review(
                origin="https://example.invalid",
            )

        self.assertEqual(response.status_code, 403)
        service.assert_not_called()

    def test_changed_document_denied(self):
        with patch(
            MODULE + ".review_document",
            side_effect=ValueError("Credential has changed."),
        ):
            response = self.post_review()

        self.assertEqual(response.status_code, 422)

    def test_invalid_digest_denied(self):
        self.payload["expected_sha256"] = "invalid"

        with patch(MODULE + ".review_document") as service:
            response = self.post_review()

        self.assertEqual(response.status_code, 422)
        service.assert_not_called()

    def test_unauthorized_access(self):
        for status in (401, 403):
            def deny():
                raise HTTPException(status_code=status)

            self.app.dependency_overrides[
                require_administrator
            ] = deny

            with patch(
                MODULE + ".retrieve_document"
            ) as retrieve, patch(
                MODULE + ".review_document"
            ) as review:
                self.assertEqual(
                    self.client.get(URL).status_code,
                    status,
                )
                self.assertEqual(
                    self.post_review().status_code,
                    status,
                )

                retrieve.assert_not_called()
                review.assert_not_called()


if __name__ == "__main__":
    unittest.main()
