"""Tests for the private administrator API."""

import unittest

from unittest.mock import patch

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from backend.api.administration import router
from backend.administration.authorization import (
    require_administrator,
)


class AdministratorAPITests(unittest.TestCase):

    def setUp(self):
        self.app = FastAPI()
        self.app.include_router(router)

        self.app.dependency_overrides[
            require_administrator
        ] = lambda: "admin@example.invalid"

        self.client = TestClient(self.app)
        self.addCleanup(self.client.close)

    def deny_access(self, status):
        def deny():
            raise HTTPException(status_code=status)

        self.app.dependency_overrides[
            require_administrator
        ] = deny

    def test_administrator_session(self):
        response = self.client.get("/api/admin/session")

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["authorized"])
        self.assertEqual(
            response.json()["email"],
            "admin@example.invalid",
        )
        self.assertEqual(
            response.headers["cache-control"],
            "no-store",
        )

    def test_application_queue(self):
        records = [{
            "verification_id": 1,
            "status": "pending",
        }]

        with patch(
            "backend.api.administration.list_applications",
            return_value=records,
        ) as service:
            response = self.client.get(
                "/api/admin/applications"
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json()["applications"],
            records,
        )
        service.assert_called_once_with(status="pending")

    def test_queue_status_filter(self):
        with patch(
            "backend.api.administration.list_applications",
            return_value=[],
        ) as service:
            response = self.client.get(
                "/api/admin/applications?status=approved"
            )

        self.assertEqual(response.status_code, 200)
        service.assert_called_once_with(status="approved")

    def test_invalid_queue_status(self):
        with patch(
            "backend.api.administration.list_applications",
            side_effect=ValueError("Invalid status"),
        ):
            response = self.client.get(
                "/api/admin/applications?status=invalid"
            )

        self.assertEqual(response.status_code, 422)

    def test_application_details(self):
        details = {
            "application": {
                "verification_id": 1,
                "status": "pending",
            },
            "documents": [],
        }

        with patch(
            "backend.api.administration.get_review_details",
            return_value=details,
        ) as service:
            response = self.client.get(
                "/api/admin/applications/1"
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), details)
        self.assertEqual(
            response.headers["cache-control"],
            "no-store",
        )
        service.assert_called_once_with(1)

    def test_missing_application(self):
        with patch(
            "backend.api.administration.get_review_details",
            return_value=None,
        ):
            response = self.client.get(
                "/api/admin/applications/999"
            )

        self.assertEqual(response.status_code, 404)

    def test_unauthenticated_endpoints_denied(self):
        self.deny_access(401)

        for path in (
            "/api/admin/session",
            "/api/admin/applications",
            "/api/admin/applications/1",
        ):
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 401)

    def test_unauthorized_endpoints_denied(self):
        self.deny_access(403)

        for path in (
            "/api/admin/session",
            "/api/admin/applications",
            "/api/admin/applications/1",
        ):
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 403)

    def test_denied_requests_never_access_private_data(self):
        self.deny_access(403)

        with patch(
            "backend.api.administration.list_applications"
        ) as queue, patch(
            "backend.api.administration.get_review_details"
        ) as details:

            self.client.get("/api/admin/applications")
            self.client.get("/api/admin/applications/1")

            queue.assert_not_called()
            details.assert_not_called()


if __name__ == "__main__":
    unittest.main()
