"""HTTP security tests for visitation intake."""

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
from backend.inquiry.database import initialize, connect
from backend.inquiry.forms import save_inquiry
from backend.inquiry.submissions import create_submission
from backend.intake.database import (
    initialize as initialize_intake,
    connect as connect_intake,
)


class IntakeAPITests(unittest.TestCase):

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)

        self.database = Path(temp.name) / "inquiry.db"
        self.intake_database = Path(temp.name) / "intake.db"
        self.auth_database = Path(temp.name) / "auth.db"

        initialize(self.database)
        initialize_intake(self.intake_database)
        initialize_auth(self.auth_database)

        self.origin = "https://directory.example.com"
        self.headers = {"Origin": self.origin}
        self.email = "client@example.com"
        self.supervisor = "supervisor@example.com"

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

        for module in (
            "backend.inquiry.submissions",
            "backend.intake.authorization",
        ):
            self.install(patch(
                f"{module}.resolve_recipient",
                return_value={
                    "registration_id": 1,
                    "account_email": self.supervisor,
                },
            ))

        for module in ("authorization", "access", "notifications"):
            self.install(patch(
                f"backend.intake.{module}.connect_inquiry",
                partial(connect, self.database),
            ))

        for module in ("authorization", "access", "notifications", "forms", "submissions"):
            self.install(patch(
                f"backend.intake.{module}.connect",
                partial(connect_intake, self.intake_database),
            ))

        self.install(patch(
            "backend.intake.notifications.DATABASE_PATH",
            self.intake_database,
        ))

        self.sender = self.install(patch(
            "backend.intake.notifications.send_email"
        ))

        save_inquiry(
            self.email,
            {
                "requester_name": "Test Client",
                "court_state": "California",
                "court_county": "Contra Costa",
                "case_number": "TEST-123",
                "substance_abuse": "Yes",
                "alcohol_abuse": "No",
                "mental_health": "Unknown",
                "substance_treatment": "Yes",
                "substance_testing": "No",
            },
            self.database,
        )

        self.submission = create_submission(
            self.email, -1, True, self.database
        )

        self.url = f"/api/intake/{self.submission}"

        self.client = TestClient(app, base_url=self.origin)
        self.addCleanup(self.client.close)

    def install(self, mock):
        result = mock.start()
        self.addCleanup(mock.stop)
        return result

    def sign_in(self, email):
        token = create_session(email, self.auth_database)
        self.client.cookies.set("sv_session", token)

    def read(self):
        return self.client.get(self.url)

    def authorize(self):
        return self.client.post(
            f"{self.url}/authorize",
            headers=self.headers,
        )

    def test_authentication_required(self):
        self.assertEqual(self.read().status_code, 401)
        self.assertEqual(self.authorize().status_code, 401)
        self.sender.assert_not_called()

    def test_origin_required(self):
        self.sign_in(self.supervisor)
        response = self.client.post(f"{self.url}/authorize")
        self.assertEqual(response.status_code, 403)
        self.sender.assert_not_called()

    def test_supervisor_access(self):
        self.sign_in(self.supervisor)
        response = self.read()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["role"], "supervisor")
        self.assertFalse(response.json()["authorized"])

    def test_client_before_authorization(self):
        self.sign_in(self.email)
        self.assertEqual(self.read().status_code, 404)
        self.assertEqual(self.authorize().status_code, 403)
        self.sender.assert_not_called()

    def test_client_after_authorization(self):
        self.sign_in(self.supervisor)
        self.assertEqual(self.authorize().status_code, 200)

        self.sign_in(self.email)
        response = self.read()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["role"], "client")
        self.assertTrue(response.json()["authorized"])
        self.assertEqual(
            response.json()["form_data"]["requester_name"],
            "Test Client",
        )
        self.assertEqual(self.authorize().status_code, 403)

    def test_unrelated_account(self):
        self.sign_in(self.supervisor)
        self.assertEqual(self.authorize().status_code, 200)

        self.sender.reset_mock()
        self.sign_in("other@example.com")

        self.assertEqual(self.read().status_code, 404)
        self.assertEqual(self.authorize().status_code, 403)
        self.sender.assert_not_called()

    def test_duplicate_authorization(self):
        self.sign_in(self.supervisor)

        self.assertEqual(self.authorize().status_code, 200)
        self.assertEqual(self.authorize().status_code, 200)

        self.sender.assert_called_once()

        destination, subject, body = self.sender.call_args.args

        self.assertEqual(destination, self.email)
        self.assertIn(
            f"/intake?submission_id={self.submission}",
            body,
        )

    def test_failed_email_retry(self):
        self.sign_in(self.supervisor)
        self.sender.side_effect = RuntimeError("SMTP failure")

        self.assertEqual(self.authorize().status_code, 503)

        data = self.read().json()
        self.assertTrue(data["authorized"])
        self.assertFalse(data["email_sent"])

        self.sender.side_effect = None

        self.assertEqual(self.authorize().status_code, 200)
        self.assertTrue(self.read().json()["email_sent"])
        self.assertEqual(self.sender.call_count, 2)

    def test_draft_isolation(self):
        self.sign_in(self.supervisor)
        self.assertEqual(self.authorize().status_code, 200)

        self.sign_in(self.email)
        response = self.client.put(
            self.url,
            headers=self.headers,
            json={"requester_name": "Updated Client"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            self.read().json()["form_data"]["requester_name"],
            "Updated Client",
        )

        self.sign_in(self.supervisor)
        self.assertEqual(
            self.read().json()["form_data"]["requester_name"],
            "Test Client",
        )

        response = self.client.put(
            self.url,
            headers=self.headers,
            json={"requester_name": "Unauthorized Edit"},
        )
        self.assertEqual(response.status_code, 403)

        self.sign_in("other@example.com")
        response = self.client.put(
            self.url,
            headers=self.headers,
            json={"requester_name": "Unauthorized Edit"},
        )
        self.assertEqual(response.status_code, 404)

        self.sign_in(self.email)
        self.assertEqual(
            self.read().json()["form_data"]["requester_name"],
            "Updated Client",
        )

    def test_save_before_authorization(self):
        self.sign_in(self.email)
        response = self.client.put(
            self.url,
            headers=self.headers,
            json={"requester_name": "Updated Client"},
        )
        self.assertEqual(response.status_code, 404)

    def test_save_requires_origin(self):
        self.sign_in(self.supervisor)
        self.assertEqual(self.authorize().status_code, 200)

        self.sign_in(self.email)
        response = self.client.put(
            self.url,
            json={"requester_name": "Updated Client"},
        )
        self.assertEqual(response.status_code, 403)

    def test_invalid_draft_fields(self):
        self.sign_in(self.supervisor)
        self.assertEqual(self.authorize().status_code, 200)

        self.sign_in(self.email)
        response = self.client.put(
            self.url,
            headers=self.headers,
            json={"requester_email": "other@example.com"},
        )
        self.assertEqual(response.status_code, 422)

    def prepare_submission(self):
        self.sign_in(self.supervisor)
        self.assertEqual(self.authorize().status_code, 200)
        self.sender.reset_mock()
        self.sign_in(self.email)

        return {
            "requester_name": "Updated Client",
            "medical_conditions": "Confidential medical information",
            "reporting_ack": "Yes",
            "intake_consent": "Yes",
        }

    def submit(self, values):
        return self.client.post(
            f"{self.url}/submit",
            headers=self.headers,
            json=values,
        )

    def test_submission_requires_acknowledgments(self):
        values = self.prepare_submission()

        for field in ("reporting_ack", "intake_consent"):
            incomplete = dict(values)
            incomplete.pop(field)

            self.assertEqual(
                self.submit(incomplete).status_code, 422
            )

        self.assertFalse(self.read().json()["submitted"])
        self.sender.assert_not_called()

    def test_successful_submission(self):
        values = self.prepare_submission()
        response = self.submit(values)

        self.assertEqual(response.status_code, 200)
        data = response.json()

        self.assertTrue(data["submitted"])
        self.assertTrue(data["submitted_at"])
        self.assertTrue(data["submission_email_sent"])
        self.assertEqual(data["form_data"], values)

        self.sender.assert_called_once()
        destination, subject, body = self.sender.call_args.args

        self.assertEqual(destination, self.supervisor)
        self.assertNotIn(values["medical_conditions"], body)

    def test_supervisor_reviews_submitted_intake(self):
        values = self.prepare_submission()
        self.assertEqual(self.submit(values).status_code, 200)

        self.sign_in(self.supervisor)
        data = self.read().json()

        self.assertTrue(data["submitted"])
        self.assertEqual(data["form_data"], values)

    def test_submitted_intake_is_read_only(self):
        values = self.prepare_submission()
        self.assertEqual(self.submit(values).status_code, 200)

        response = self.client.put(
            self.url,
            headers=self.headers,
            json={"requester_name": "Changed Name"},
        )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            self.read().json()["form_data"], values
        )

    def test_duplicate_submission(self):
        values = self.prepare_submission()

        first = self.submit(values)
        second = self.submit(values)

        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(
            first.json()["submitted_at"],
            second.json()["submitted_at"],
        )

        self.sender.assert_called_once()

        changed = dict(values)
        changed["requester_name"] = "Changed Name"

        self.assertEqual(self.submit(changed).status_code, 422)

    def test_submission_email_retry(self):
        values = self.prepare_submission()
        self.sender.side_effect = RuntimeError("SMTP failure")

        response = self.submit(values)

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["submitted"])
        self.assertFalse(response.json()["submission_email_sent"])

        self.sender.side_effect = None

        response = self.submit(values)

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["submission_email_sent"])
        self.assertEqual(self.sender.call_count, 2)

    def test_unauthorized_submission(self):
        values = self.prepare_submission()

        self.sign_in(self.supervisor)
        self.assertEqual(self.submit(values).status_code, 403)

        self.sign_in("other@example.com")
        self.assertEqual(self.submit(values).status_code, 404)

        self.sender.assert_not_called()

    def test_submission_requires_origin(self):
        values = self.prepare_submission()

        response = self.client.post(
            f"{self.url}/submit",
            json=values,
        )

        self.assertEqual(response.status_code, 403)
        self.sender.assert_not_called()

    def test_inherited_safety_and_court_fields(self):
        self.sign_in(self.supervisor)
        self.assertEqual(self.authorize().status_code, 200)

        self.sign_in(self.email)
        response = self.read()
        self.assertEqual(response.status_code, 200)

        values = response.json()["form_data"]

        expected = {
            "court_state": "California",
            "court_county": "Contra Costa",
            "case_number": "TEST-123",
            "substance_abuse": "Yes",
            "alcohol_abuse": "No",
            "mental_health": "Unknown",
            "substance_treatment": "Yes",
            "substance_testing": "No",
        }

        for field, value in expected.items():
            self.assertEqual(values[field], value)

        values["reporting_ack"] = "Yes"
        values["intake_consent"] = "Yes"

        response = self.submit(values)
        self.assertEqual(response.status_code, 200)

        self.sign_in(self.supervisor)
        saved = self.read().json()["form_data"]

        for field, value in expected.items():
            self.assertEqual(saved[field], value)

    def test_no_cache(self):
        self.sign_in(self.supervisor)
        response = self.read()

        self.assertEqual(
            response.headers["cache-control"],
            "no-store",
        )


if __name__ == "__main__":
    unittest.main()
