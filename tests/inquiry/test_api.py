"""HTTP security tests for visitation inquiries."""

import os
import tempfile
import unittest

from pathlib import Path
from functools import partial
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.main import app
from backend.auth.database import initialize as initialize_auth
from backend.auth.sessions import create_session, get_session_email
from backend.inquiry.database import initialize
from backend.inquiry.forms import get_inquiry, save_inquiry
from backend.inquiry.allowance import get_allowance
from backend.inquiry.submissions import create_submission
from backend.inquiry.notifications import notify_supervisor


class InquiryAPITests(unittest.TestCase):

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)

        self.database = Path(temp.name) / "inquiry.db"
        self.auth_database = Path(temp.name) / "auth.db"

        initialize(self.database)
        initialize_auth(self.auth_database)

        self.origin = "https://directory.example.com"
        self.email = "client@example.com"
        self.headers = {"Origin": self.origin}

        self.install(patch.dict(os.environ, {
            "AUTH_BASE_URL": self.origin,
        }))

        self.install(patch(
            "backend.api.registration.get_session_email",
            partial(
                get_session_email,
                database_path=self.auth_database,
            ),
        ))

        self.install(patch(
            "backend.api.registration.get_account_purpose",
            return_value="register",
        ))

        for function in (
            get_inquiry,
            get_allowance,
            save_inquiry,
            create_submission,
            notify_supervisor,
        ):
            self.install(patch(
                f"backend.api.inquiry.{function.__name__}",
                partial(function, database_path=self.database),
            ))

        for module in ("submissions", "notifications"):
            self.install(patch(
                f"backend.inquiry.{module}.resolve_recipient",
                return_value={
                    "registration_id": 1,
                    "account_email": "supervisor@example.com",
                },
            ))

        self.sender = self.install(patch(
            "backend.inquiry.notifications.send_email"
        ))

        self.client = TestClient(app, base_url=self.origin)
        self.addCleanup(self.client.close)

    def install(self, mock):
        result = mock.start()
        self.addCleanup(mock.stop)
        return result

    def sign_in(self, email=None):
        token = create_session(
            email or self.email,
            self.auth_database,
        )
        self.client.cookies.set("sv_session", token)

    def save(self):
        return self.client.put(
            "/api/inquiry",
            json={"requester_name": "Test Client"},
            headers=self.headers,
        )

    def submit(self, consent=True):
        return self.client.post(
            "/api/inquiry/submit",
            json={
                "supervisor_id": -1,
                "consent": consent,
            },
            headers=self.headers,
        )

    def test_authentication_required(self):
        self.assertEqual(
            self.client.get("/api/inquiry").status_code, 401
        )
        self.assertEqual(self.save().status_code, 401)
        self.assertEqual(self.submit().status_code, 401)
        self.assertEqual(
            self.client.post(
                "/api/inquiry/retry/1",
                headers=self.headers,
            ).status_code, 401
        )
        self.sender.assert_not_called()

    def test_origin_required(self):
        self.sign_in()
        response = self.client.put(
            "/api/inquiry",
            json={"requester_name": "Test Client"},
        )
        self.assertEqual(response.status_code, 403)

    def test_client_isolation(self):
        self.sign_in()
        self.assertEqual(self.save().status_code, 200)

        self.sign_in("other@example.com")
        response = self.client.get("/api/inquiry")

        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.json()["inquiry"])

    def test_consent_required(self):
        self.sign_in()
        self.assertEqual(self.save().status_code, 200)
        self.assertEqual(self.submit(False).status_code, 422)
        self.sender.assert_not_called()

    def test_successful_submission(self):
        self.sign_in()
        self.assertEqual(self.save().status_code, 200)

        response = self.submit()
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["email_sent"])

        self.submit()
        self.sender.assert_called_once()

    def test_failed_email_retry(self):
        self.sign_in()
        self.assertEqual(self.save().status_code, 200)

        self.sender.side_effect = RuntimeError("SMTP failure")
        response = self.submit()

        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["email_sent"])

        submission_id = response.json()["submission_id"]
        self.sender.side_effect = None

        response = self.client.post(
            f"/api/inquiry/retry/{submission_id}",
            headers=self.headers,
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["email_sent"])

    def test_unauthorized_retry(self):
        self.sign_in()
        self.assertEqual(self.save().status_code, 200)

        self.sender.side_effect = RuntimeError("SMTP failure")
        submission_id = self.submit().json()["submission_id"]

        self.sender.reset_mock()
        self.sender.side_effect = None

        self.sign_in("other@example.com")

        response = self.client.post(
            f"/api/inquiry/retry/{submission_id}",
            headers=self.headers,
        )

        self.assertEqual(response.status_code, 422)
        self.sender.assert_not_called()

    def test_safety_and_court_fields(self):
        self.sign_in()

        values = {
            "requester_name": "Test Client",
            "court_state": "California",
            "court_county": "Contra Costa",
            "case_number": "TEST-123",
            "substance_abuse": "Yes",
            "alcohol_abuse": "No",
            "mental_health": "Unknown",
            "substance_treatment": "Yes",
            "substance_testing": "No",
        }

        response = self.client.put(
            "/api/inquiry",
            json=values,
            headers=self.headers,
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.submit().status_code, 200)

        self.sender.assert_called_once()
        body = self.sender.call_args.args[2]

        for field, value in values.items():
            self.assertIn(value, body)

        self.assertIn("Alcohol abuse concerns: No", body)
        self.assertIn("Substance abuse concerns: Yes", body)
        self.assertIn("Court-ordered alcohol or drug testing: No", body)

    def test_invalid_safety_fields(self):
        self.sign_in()

        for field in (
            "substance_abuse",
            "alcohol_abuse",
            "mental_health",
            "substance_treatment",
            "substance_testing",
        ):
            response = self.client.put(
                "/api/inquiry",
                json={field: "Invalid"},
                headers=self.headers,
            )
            self.assertEqual(response.status_code, 422)

    def test_no_cache(self):
        self.sign_in()
        response = self.client.get("/api/inquiry")
        self.assertEqual(
            response.headers["cache-control"], "no-store"
        )


if __name__ == "__main__":
    unittest.main()
