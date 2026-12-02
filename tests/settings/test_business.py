"""Business settings and administrator security tests."""

import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.main import app
from backend.registration.database import initialize, connect
from backend.settings.business import DEFAULT_SETTINGS


class BusinessSettingsTests(unittest.TestCase):

    def setUp(self):
        environment = patch.dict(os.environ, {
            "AUTH_BASE_URL": "https://supervisedvisitproviders.com",
        })
        environment.start()
        self.addCleanup(environment.stop)

        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)

        self.database = Path(directory.name) / "registration.db"
        initialize(self.database)

        connection_patch = patch(
            "backend.settings.api.connect",
            side_effect=lambda: connect(self.database),
        )
        connection_patch.start()
        self.addCleanup(connection_patch.stop)

        self.client = TestClient(
            app,
            base_url="http://localhost:5173",
            client=("127.0.0.1", 50000),
        )
        self.addCleanup(self.client.close)

        empty_allowlist = patch(
            "backend.administration.authorization.administrator_emails",
            return_value=set(),
        )
        empty_allowlist.start()
        self.addCleanup(empty_allowlist.stop)

        self.endpoint = "/api/admin/settings/business"
        self.headers = {"Origin": "http://localhost:5173"}

    def authorize(self):
        authorization = patch(
            "backend.administration.authorization.administrator_emails",
            return_value={"administrator@example.com"},
        )
        authorization.start()
        self.addCleanup(authorization.stop)

    def test_remote_administrator_blocked(self):
        self.authorize()

        with TestClient(
            app,
            base_url="http://localhost:5173",
            client=("192.0.2.10", 50000),
        ) as remote:
            self.assertEqual(
                remote.get(self.endpoint).status_code, 403
            )
            self.assertEqual(
                remote.put(
                    self.endpoint,
                    json=DEFAULT_SETTINGS,
                    headers=self.headers,
                ).status_code, 403
            )

    def test_forwarded_request_blocked(self):
        self.authorize()

        response = self.client.put(
            self.endpoint,
            json=DEFAULT_SETTINGS,
            headers={
                **self.headers,
                "X-Forwarded-For": "192.0.2.10",
            },
        )

        self.assertEqual(response.status_code, 403)

    def test_public_hostname_blocked(self):
        self.authorize()

        response = self.client.get(
            self.endpoint,
            headers={"Host": "supervisedvisitproviders.com"},
        )

        self.assertEqual(response.status_code, 403)

    def test_missing_origin_blocked(self):
        self.authorize()

        response = self.client.put(
            self.endpoint,
            json=DEFAULT_SETTINGS,
        )

        self.assertEqual(response.status_code, 403)

    def test_public_business_information(self):
        response = self.client.get("/api/settings/business")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), DEFAULT_SETTINGS)
        self.assertEqual(
            response.headers["cache-control"],
            "no-store",
        )

    def test_public_settings_cannot_be_modified(self):
        response = self.client.put(
            "/api/settings/business",
            json=DEFAULT_SETTINGS,
        )
        self.assertEqual(response.status_code, 405)

    def test_unauthorized_read(self):
        response = self.client.get(self.endpoint)
        self.assertIn(response.status_code, (401, 403))

    def test_unauthorized_write(self):
        response = self.client.put(
            self.endpoint,
            json=DEFAULT_SETTINGS,
            headers=self.headers,
        )
        self.assertIn(response.status_code, (401, 403))

    def test_default_settings(self):
        self.authorize()
        response = self.client.get(self.endpoint)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), DEFAULT_SETTINGS)

    def test_update_contact_email(self):
        self.authorize()

        values = {
            **DEFAULT_SETTINGS,
            "contact_email": "contact@example.com",
        }

        response = self.client.put(
            self.endpoint,
            json=values,
            headers=self.headers,
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            self.client.get(self.endpoint).json(),
            values,
        )

    def test_future_llc_conversion(self):
        self.authorize()

        values = {
            **DEFAULT_SETTINGS,
            "business_name": "Example LLC",
            "legal_operator": "Example LLC",
            "business_structure": "LLC",
        }

        response = self.client.put(
            self.endpoint,
            json=values,
            headers=self.headers,
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), values)

    def test_invalid_email(self):
        self.authorize()

        response = self.client.put(
            self.endpoint,
            json={
                **DEFAULT_SETTINGS,
                "contact_email": "invalid-email",
            },
            headers=self.headers,
        )

        self.assertEqual(response.status_code, 422)
        self.assertEqual(
            self.client.get(self.endpoint).json(),
            DEFAULT_SETTINGS,
        )

    def test_cross_origin_write_rejected(self):
        self.authorize()

        response = self.client.put(
            self.endpoint,
            json=DEFAULT_SETTINGS,
            headers={"Origin": "https://untrusted.example"},
        )

        self.assertEqual(response.status_code, 403)


if __name__ == "__main__":
    unittest.main()
