"""HTTP integration tests for professional verification."""

import os
import tempfile
import unittest

from functools import partial
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.main import app
from backend.auth.database import initialize as initialize_auth
from backend.auth.sessions import create_session, get_session_email
from backend.registration.database import initialize as initialize_registration
from backend.registration.profiles import save_profile
from backend.verification.submission import submit_application
from backend.verification.database import initialize
from backend.verification.applications import (
    get_application,
    save_application,
)


class VerificationAPITests(unittest.TestCase):

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)

        self.auth_path = Path(temp.name) / "auth.db"
        self.path = Path(temp.name) / "registration.db"

        initialize_auth(self.auth_path)
        initialize_registration(self.path)
        initialize(self.path)

        self.origin = "https://directory.example.com"
        self.email = "provider@example.invalid"
        self.headers = {"Origin": self.origin}
        self.endpoint = "/api/verification/application"

        patches = {
            "backend.api.registration.get_session_email":
                partial(
                    get_session_email,
                    database_path=self.auth_path,
                ),
            "backend.api.verification.get_application":
                partial(
                    get_application,
                    database_path=self.path,
                ),
            "backend.api.verification.save_application":
                partial(
                    save_application,
                    database_path=self.path,
                ),
        }

        patches["backend.api.verification.submit_application"] = partial(
            submit_application,
            database_path=self.path,
        )

        for target in (
            "backend.api.verification.notify_saved_submission",
            "backend.api.verification.confirm_saved_directory",
        ):
            mock = patch(target)
            mock.start()
            self.addCleanup(mock.stop)

        for target, replacement in patches.items():
            mock = patch(target, replacement)
            mock.start()
            self.addCleanup(mock.stop)

        env = patch.dict(os.environ, {
            "AUTH_BASE_URL": self.origin,
            "AUTH_EMAIL_ENABLED": "0",
        })
        env.start()
        self.addCleanup(env.stop)

        self.client = TestClient(app, base_url=self.origin)
        self.addCleanup(self.client.close)

    def sign_in(self, email=None):
        token = create_session(
            email or self.email,
            self.auth_path,
        )
        self.client.cookies.set("sv_session", token)

    def read(self):
        return self.client.get(self.endpoint)

    def save(self, **changes):
        values = {
            "court_listed": "yes",
            "state_code": "CA",
            **changes,
        }

        return self.client.patch(
            self.endpoint,
            json=values,
            headers=self.headers,
        )

    def test_authentication_required(self):
        self.assertEqual(self.read().status_code, 401)
        self.assertEqual(self.save().status_code, 401)

    def test_new_application(self):
        self.sign_in()
        response = self.read()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {
            "application": None,
        })

    def test_save_and_retrieve(self):
        self.sign_in()

        save_profile(
            self.email,
            {
                "first_name": "Test",
                "last_name": "Provider",
                "provider_type": "individual",
                "phone": "9255550100",
                "zip_code": "94526",
                "state_code": "CA",
                "county": "Contra Costa",
            },
            database_path=self.path,
        )

        response = self.save(
            court_directory_url="https://court.example.invalid/list"
        )

        self.assertEqual(response.status_code, 200, response.text)

        application = response.json()["application"]

        self.assertEqual(application["status"], "pending")
        self.assertEqual(application["court_listed"], "yes")
        self.assertEqual(application["state_code"], "CA")

        self.assertEqual(
            self.read().json()["application"],
            application,
        )

    def test_optional_directory_link(self):
        self.sign_in()
        response = self.save()

        self.assertEqual(response.status_code, 200)
        self.assertIsNone(
            response.json()["application"]["court_directory_url"]
        )

    def test_manual_review_path(self):
        self.sign_in()
        response = self.save(court_listed="no")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json()["application"]["court_listed"],
            "no",
        )

    def test_unsure_path(self):
        self.sign_in()
        response = self.save(court_listed="unsure")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json()["application"]["court_listed"],
            "unsure",
        )

    def test_account_isolation(self):
        self.sign_in()
        self.assertEqual(self.save().status_code, 200)

        self.sign_in("other@example.invalid")
        self.assertIsNone(self.read().json()["application"])

        self.assertEqual(
            self.save(court_listed="no").status_code,
            200,
        )

        self.sign_in()
        self.assertEqual(
            self.read().json()["application"]["court_listed"],
            "yes",
        )

    def test_protected_fields(self):
        self.sign_in()

        for field, value in (
            ("status", "approved"),
            ("account_email", "other@example.invalid"),
            ("reviewed_by", "admin"),
            ("review_notes", "Approved"),
            ("verification_method", "court_directory"),
            ("approved_at", "2026-11-30"),
            ("expires_at", "2028-11-30"),
        ):
            with self.subTest(field=field):
                response = self.save(**{field: value})
                self.assertEqual(response.status_code, 422)

        self.assertIsNone(self.read().json()["application"])

    def test_invalid_state(self):
        self.sign_in()
        self.assertEqual(
            self.save(state_code="ZZ").status_code,
            422,
        )

    def test_nationwide_state(self):
        self.sign_in()
        self.assertEqual(
            self.save(state_code="OR").status_code,
            200,
        )

    def test_invalid_path(self):
        self.sign_in()
        self.assertEqual(
            self.save(court_listed="invalid").status_code,
            422,
        )

    def test_invalid_url(self):
        self.sign_in()
        self.assertEqual(
            self.save(
                court_directory_url="javascript:alert(1)"
            ).status_code,
            422,
        )

    def test_origin_required(self):
        self.sign_in()

        response = self.client.patch(
            self.endpoint,
            json={
                "court_listed": "yes",
                "state_code": "CA",
            },
        )

        self.assertEqual(response.status_code, 403)

    def test_no_cache(self):
        self.sign_in()
        response = self.read()

        self.assertEqual(
            response.headers.get("cache-control"),
            "no-store",
        )


if __name__ == "__main__":
    unittest.main()
