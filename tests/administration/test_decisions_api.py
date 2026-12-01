"""Tests for private administrator application decisions."""

import os
import unittest

from unittest.mock import patch

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from backend.api.administrator_decisions import router
from backend.administration.authorization import (
    require_administrator,
)


MODULE = "backend.api.administrator_decisions"
ORIGIN = "https://supervisedvisitproviders.com"
EMAIL = "admin@example.invalid"
URL = "/api/admin/applications/1/decision"


class AdministratorDecisionTests(unittest.TestCase):

    def setUp(self):
        notifier = patch(MODULE + ".notify_saved_decision")
        self.notifier = notifier.start()
        self.addCleanup(notifier.stop)

        self.app = FastAPI()
        self.app.include_router(router)

        self.app.dependency_overrides[
            require_administrator
        ] = lambda: EMAIL

        self.client = TestClient(
            self.app,
            base_url=ORIGIN,
        )
        self.addCleanup(self.client.close)

        environment = patch.dict(
            os.environ,
            {"AUTH_BASE_URL": ORIGIN},
        )
        environment.start()
        self.addCleanup(environment.stop)

        self.payload = {
            "expected_submission_revision": 1,
            "decision": "approved",
            "verification_method": "credential_review",
        }

    def post(self, origin=ORIGIN):
        return self.client.post(
            URL,
            json=self.payload,
            headers={"Origin": origin},
        )

    def test_approve_application(self):
        with patch(
            MODULE + ".approve_application",
            return_value={"status": "approved"},
        ) as service:
            response = self.post()

        self.assertEqual(response.status_code, 200)

        service.assert_called_once_with(
            1,
            expected_submission_revision=1,
            verification_method="credential_review",
            reviewed_by=EMAIL,
            notes=None,
        )

    def test_successful_decision_notifies_provider(self):
        with patch(
            MODULE + ".approve_application",
            return_value={"status": "approved"},
        ):
            response = self.post()

        self.assertEqual(response.status_code, 200)

        self.notifier.assert_called_once_with(
            1,
            1,
            "approved",
        )

    def test_failed_decision_does_not_notify_provider(self):
        with patch(
            MODULE + ".approve_application",
            side_effect=ValueError("Verification incomplete."),
        ):
            response = self.post()

        self.assertEqual(response.status_code, 422)
        self.notifier.assert_not_called()

    def test_incomplete_verification_denied(self):
        with patch(
            MODULE + ".approve_application",
            side_effect=ValueError(
                "Successful identity verification is required."
            ),
        ):
            response = self.post()

        self.assertEqual(response.status_code, 422)

    def test_approval_requires_method(self):
        del self.payload["verification_method"]

        with patch(
            MODULE + ".approve_application"
        ) as service:
            response = self.post()

        self.assertEqual(response.status_code, 422)
        service.assert_not_called()

    def test_reject_application(self):
        self.payload["decision"] = "rejected"
        self.payload["notes"] = "Required credentials invalid."

        with patch(
            MODULE + ".review_application",
            return_value={"status": "rejected"},
        ) as service:
            response = self.post()

        self.assertEqual(response.status_code, 200)

        service.assert_called_once_with(
            1,
            "rejected",
            EMAIL,
            notes="Required credentials invalid.",
            expected_submission_revision=1,
        )

    def test_request_information(self):
        self.payload["decision"] = (
            "additional_information_required"
        )
        self.payload["notes"] = "Provide current certificate."

        with patch(
            MODULE + ".review_application",
            return_value={
                "status": "additional_information_required"
            },
        ) as service:
            response = self.post()

        self.assertEqual(response.status_code, 200)

        service.assert_called_once_with(
            1,
            "additional_information_required",
            EMAIL,
            notes="Provide current certificate.",
            expected_submission_revision=1,
        )

    def test_negative_decisions_require_reason(self):
        with patch(
            MODULE + ".review_application"
        ) as service:

            for decision in (
                "rejected",
                "additional_information_required",
            ):
                self.payload["decision"] = decision
                self.assertEqual(
                    self.post().status_code,
                    422,
                )

            service.assert_not_called()

    def test_external_origin_denied(self):
        with patch(
            MODULE + ".approve_application"
        ) as service:
            response = self.post(
                origin="https://example.invalid",
            )

        self.assertEqual(response.status_code, 403)
        service.assert_not_called()

    def test_invalid_revision_denied(self):
        self.payload["expected_submission_revision"] = 0

        with patch(
            MODULE + ".approve_application"
        ) as service:
            response = self.post()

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
                MODULE + ".approve_application"
            ) as approve, patch(
                MODULE + ".review_application"
            ) as review:

                self.payload["decision"] = "approved"
                self.assertEqual(
                    self.post().status_code,
                    status,
                )

                self.payload["decision"] = "rejected"
                self.payload["notes"] = "Test rejection."

                self.assertEqual(
                    self.post().status_code,
                    status,
                )

                approve.assert_not_called()
                review.assert_not_called()


if __name__ == "__main__":
    unittest.main()
