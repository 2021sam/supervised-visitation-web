import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException
from fastapi.testclient import TestClient

from backend.main import app
from backend.crm.database import initialize


class CRMTests(unittest.TestCase):

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)

        database = patch(
            "backend.crm.database.DATABASE_PATH",
            Path(temp.name) / "crm.db",
        )
        database.start()
        self.addCleanup(database.stop)
        initialize()

        origin = patch.dict(os.environ, {
            "AUTH_BASE_URL": "https://directory.example.com",
        })
        origin.start()
        self.addCleanup(origin.stop)

        auth = patch("backend.api.crm.require_verified_email")
        self.auth = auth.start()
        self.addCleanup(auth.stop)

        self.email = "family@example.com"
        self.auth.return_value = self.email
        self.client = TestClient(app)
        self.headers = {
            "Origin": "https://directory.example.com",
            "X-CRM-Account": self.email,
        }
        self.records = {"1": {"notes": "Test notes"}}

    def test_new_account(self):
        response = self.client.get("/api/crm", headers=self.headers)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {
            "exists": False,
            "records": {},
        })

    def test_save_and_load(self):
        response = self.client.put(
            "/api/crm", json=self.records, headers=self.headers
        )
        self.assertEqual(response.status_code, 200)

        response = self.client.get("/api/crm", headers=self.headers)
        self.assertEqual(response.json()["records"], self.records)
        self.assertEqual(response.headers["Cache-Control"], "no-store")

    def test_account_isolation(self):
        self.client.put(
            "/api/crm", json=self.records, headers=self.headers
        )

        self.auth.return_value = "other@example.com"
        self.headers["X-CRM-Account"] = "other@example.com"

        response = self.client.get("/api/crm", headers=self.headers)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["records"], {})

    def test_account_mismatch(self):
        self.headers["X-CRM-Account"] = "other@example.com"

        response = self.client.get("/api/crm", headers=self.headers)
        self.assertEqual(response.status_code, 409)

        response = self.client.put(
            "/api/crm", json=self.records, headers=self.headers
        )
        self.assertEqual(response.status_code, 409)

    def test_unauthenticated(self):
        self.auth.side_effect = HTTPException(status_code=401)

        response = self.client.get("/api/crm", headers=self.headers)
        self.assertEqual(response.status_code, 401)

        response = self.client.put(
            "/api/crm", json=self.records, headers=self.headers
        )
        self.assertEqual(response.status_code, 401)

    def test_cross_origin_write(self):
        self.headers["Origin"] = "https://other.example.com"

        response = self.client.put(
            "/api/crm", json=self.records, headers=self.headers
        )
        self.assertEqual(response.status_code, 403)

    def test_storage_limit(self):
        response = self.client.put(
            "/api/crm",
            json={"1": {"notes": "x" * 1000001}},
            headers=self.headers,
        )
        self.assertEqual(response.status_code, 413)
