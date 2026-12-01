"""HTTP integration tests for verification submission."""

import os
import tempfile
import unittest

from contextlib import closing
from functools import partial
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.main import app

from backend.auth.database import (
    initialize as initialize_auth,
)
from backend.auth.sessions import (
    create_session,
    get_session_email,
)
from backend.registration.database import (
    connect,
    initialize as initialize_registration,
)
from backend.registration.profiles import save_profile

from backend.verification.database import initialize
from backend.verification.applications import (
    get_application,
    save_application,
)
from backend.verification.submission import submit_application


class VerificationSubmissionAPITests(unittest.TestCase):

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)

        root = Path(temp.name)

        self.auth_path = root / "auth.db"
        self.database_path = root / "registration.db"

        self.email = "provider@example.invalid"
        self.origin = "https://directory.example.com"

        initialize_auth(self.auth_path)
        initialize_registration(self.database_path)
        initialize(self.database_path)

        patches = [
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
                "backend.api.verification.submit_application",
                partial(
                    submit_application,
                    database_path=self.database_path,
                ),
            ),
        ]

        for item in patches:
            item.start()
            self.addCleanup(item.stop)

        notification = patch(
            "backend.api.verification.notify_saved_submission"
        )
        self.notification = notification.start()
        self.addCleanup(notification.stop)


        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def sign_in(self, email=None):
        token = create_session(
            email or self.email,
            self.auth_path,
        )

        self.client.cookies.set("sv_session", token)

    def create_profile(self, email=None, **overrides):
        values = {
            "first_name": "Test",
            "last_name": "Provider",
            "provider_type": "individual",
            "phone": "9255550100",
            "zip_code": "94526",
            "state_code": "CA",
            "county": "Contra Costa",
        }

        values.update(overrides)

        return save_profile(
            email or self.email,
            values,
            database_path=self.database_path,
        )

    def create_application(
        self,
        pathway="yes",
        state="CA",
        email=None,
    ):
        return save_application(
            email or self.email,
            pathway,
            state,
            database_path=self.database_path,
        )

    def submit(self, **kwargs):
        return self.client.post(
            "/api/verification/submit",
            headers={"Origin": self.origin},
            **kwargs,
        )

    def test_authentication_required(self):
        response = self.submit()

        self.assertEqual(response.status_code, 401)

    def test_origin_required(self):
        self.sign_in()

        response = self.client.post(
            "/api/verification/submit",
        )

        self.assertEqual(response.status_code, 403)

    def test_invalid_origin_rejected(self):
        self.sign_in()

        response = self.client.post(
            "/api/verification/submit",
            headers={
                "Origin": "https://untrusted.example.invalid",
            },
        )

        self.assertEqual(response.status_code, 403)

    def test_application_required(self):
        self.sign_in()
        self.create_profile()

        response = self.submit()

        self.assertEqual(response.status_code, 422)
        self.assertIn(
            "Save your verification selection first",
            response.json()["detail"],
        )

    def test_profile_required(self):
        self.sign_in()
        self.create_application()

        response = self.submit()

        self.assertEqual(response.status_code, 422)
        self.assertIn(
            "Save your provider profile first",
            response.json()["detail"],
        )

    def test_successful_submission(self):
        self.sign_in()
        self.create_profile()
        self.create_application()

        response = self.submit()

        self.assertEqual(response.status_code, 200)

        application = response.json()["application"]

        self.assertEqual(application["status"], "pending")
        self.assertIsNotNone(application["submitted_at"])
        self.assertIsNone(application["approved_at"])

    def test_incomplete_profile_rejected(self):
        self.sign_in()
        self.create_profile(first_name="")
        self.create_application()

        response = self.submit()

        self.assertEqual(response.status_code, 422)
        self.assertIn(
            "first name",
            response.json()["detail"],
        )

    def test_state_mismatch_rejected(self):
        self.sign_in()
        self.create_profile()
        self.create_application(state="OR")

        response = self.submit()

        self.assertEqual(response.status_code, 422)
        self.assertIn(
            "verification state must match",
            response.json()["detail"],
        )

    def test_missing_credentials_rejected(self):
        self.sign_in()
        self.create_profile()
        self.create_application(pathway="no")

        response = self.submit()

        self.assertEqual(response.status_code, 422)
        self.assertIn(
            "Upload the following credential documents",
            response.json()["detail"],
        )

    def test_unsure_path_allowed(self):
        self.sign_in()
        self.create_profile()
        self.create_application(pathway="unsure")

        response = self.submit()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json()["application"]["status"],
            "pending",
        )

    def test_duplicate_submission_rejected(self):
        self.sign_in()
        self.create_profile()
        self.create_application()

        self.assertEqual(self.submit().status_code, 200)
        self.assertEqual(self.submit().status_code, 422)

    def test_account_isolation(self):
        other = "other@example.invalid"

        self.sign_in()
        self.create_profile()
        self.create_application()

        self.create_profile(email=other)
        self.create_application(email=other)

        response = self.submit(json={
            "account_email": other,
        })

        self.assertEqual(response.status_code, 200)

        own = get_application(
            self.email,
            self.database_path,
        )

        other_application = get_application(
            other,
            self.database_path,
        )

        self.assertEqual(own["status"], "pending")
        self.assertEqual(
            other_application["status"],
            "draft",
        )

    def test_client_cannot_approve_application(self):
        self.sign_in()
        self.create_profile()
        self.create_application()

        response = self.submit(json={
            "status": "approved",
            "verification_method": "court_directory",
            "reviewed_by": "administrator",
        })

        self.assertEqual(response.status_code, 200)

        application = response.json()["application"]

        self.assertEqual(application["status"], "pending")
        self.assertIsNone(application["approved_at"])
        self.assertNotIn("reviewed_by", application)

    def test_submission_does_not_publish(self):
        self.sign_in()
        self.create_profile()
        self.create_application()

        self.assertEqual(self.submit().status_code, 200)

        with closing(connect(self.database_path)) as db:
            profile = db.execute("""
                SELECT status
                FROM registrations
                WHERE account_email = ?
            """, (self.email,)).fetchone()

        self.assertEqual(profile["status"], "hidden")

    def test_successful_submission_notifies_admin(self):
        self.sign_in()
        self.create_profile()
        self.create_application()

        response = self.submit()

        self.assertEqual(response.status_code, 200)
        self.notification.assert_called_once_with(self.email)

    def test_failed_submission_does_not_notify_admin(self):
        self.sign_in()
        self.create_profile()

        response = self.submit()

        self.assertEqual(response.status_code, 422)
        self.notification.assert_not_called()

    def test_duplicate_submission_notifies_only_once(self):
        self.sign_in()
        self.create_profile()
        self.create_application()

        self.assertEqual(self.submit().status_code, 200)
        self.assertEqual(self.submit().status_code, 422)

        self.notification.assert_called_once_with(self.email)

    def test_unauthenticated_submission_does_not_notify(self):
        self.assertEqual(self.submit().status_code, 401)
        self.notification.assert_not_called()

    def test_notification_failure_preserves_submission(self):
        self.sign_in()
        self.create_profile()
        self.create_application()

        self.notification.return_value = False

        response = self.submit()

        self.assertEqual(response.status_code, 200)

        application = get_application(
            self.email,
            self.database_path,
        )

        self.assertEqual(application["status"], "pending")
        self.notification.assert_called_once_with(self.email)

    def test_no_cache(self):
        self.sign_in()
        self.create_profile()
        self.create_application()

        response = self.submit()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.headers.get("cache-control"),
            "no-store",
        )


if __name__ == "__main__":
    unittest.main()
