"""Tests for administrator professional verification endpoints."""

import os
import unittest

from unittest.mock import patch

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from backend.api.administrator_verification import router
from backend.administration.authorization import (
    require_administrator,
)


MODULE = "backend.api.administrator_verification"
ORIGIN = "https://supervisedvisitproviders.com"
EMAIL = "admin@example.invalid"
BASE = "/api/admin/applications/1"


class AdministratorVerificationTests(unittest.TestCase):

    def setUp(self):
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

        self.identity = {
            "expected_submission_revision": 1,
            "status": "verified",
            "review_notes": "Live video identity check completed.",
            "verified_first_name": "Example",
            "verified_last_name": "Provider",
        }

        self.qualification = {
            "expected_submission_revision": 1,
            "qualification_type": "professional_training",
            "status": "confirmed",
            "review_notes": "Training issuer confirmed.",
            "evidence_reference": "Training certificate reviewed.",
        }

    def post(self, endpoint, payload, origin=ORIGIN):
        return self.client.post(
            BASE + endpoint,
            json=payload,
            headers={"Origin": origin},
        )

    def requirements(self, court_listed, provider_type, state="CA"):
        details = {
            "application": {
                "state_code": state,
                "court_listed": court_listed,
            },
            "profile": {
                "provider_type": provider_type,
            },
        }

        with patch(
            MODULE + ".get_review_details",
            return_value=details,
        ):
            return self.client.get(BASE + "/requirements")

    def test_manual_requirements(self):
        response = self.requirements("no", "individual")
        self.assertEqual(response.status_code, 200)

        result = response.json()

        self.assertTrue(result["identity_required"])
        self.assertFalse(result["court_evidence_required"])
        self.assertEqual(
            result["verification_method"],
            "credential_review",
        )
        self.assertEqual(
            tuple(result["qualification_requirements"]),
            ("professional_eligibility",),
        )
        self.assertNotIn(
            "qualifications_declaration",
            result["qualification_requirements"],
        )

    def test_court_requirements(self):
        response = self.requirements("yes", "individual")
        result = response.json()

        self.assertEqual(response.status_code, 200)
        self.assertTrue(result["court_evidence_required"])
        self.assertEqual(
            len(result["qualification_requirements"]),
            4,
        )

    def test_agency_requirements(self):
        response = self.requirements("no", "agency")

        self.assertEqual(response.status_code, 200)
        self.assertIn(
            "agency_authorization",
            response.json()["qualification_requirements"],
        )

    def test_unconfigured_state(self):
        response = self.requirements(
            "no",
            "individual",
            "NY",
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["policy_configured"])
        self.assertIsNone(
            response.json()["qualification_requirements"]
        )

    def test_missing_application(self):
        with patch(
            MODULE + ".get_review_details",
            return_value=None,
        ):
            response = self.client.get(BASE + "/requirements")

        self.assertEqual(response.status_code, 404)

    def test_identity_decision(self):
        with patch(
            MODULE + ".record_identity_check",
            return_value={"status": "verified"},
        ) as service:
            response = self.post(
                "/identity",
                self.identity,
            )

        self.assertEqual(response.status_code, 200)

        service.assert_called_once_with(
            1,
            reviewed_by=EMAIL,
            verified_middle_name=None,
            **self.identity,
        )

    def test_qualification_decision(self):
        with patch(
            MODULE + ".record_qualification_check",
            return_value={"status": "confirmed"},
        ) as service:
            response = self.post(
                "/qualifications",
                self.qualification,
            )

        self.assertEqual(response.status_code, 200)

        service.assert_called_once_with(
            1,
            reviewed_by=EMAIL,
            valid_until=None,
            **self.qualification,
        )

    def test_identity_validation_error(self):
        with patch(
            MODULE + ".record_identity_check",
            side_effect=ValueError("Name does not match."),
        ):
            response = self.post(
                "/identity",
                self.identity,
            )

        self.assertEqual(response.status_code, 422)

    def test_qualification_validation_error(self):
        with patch(
            MODULE + ".record_qualification_check",
            side_effect=ValueError("Evidence required."),
        ):
            response = self.post(
                "/qualifications",
                self.qualification,
            )

        self.assertEqual(response.status_code, 422)

    def test_external_origin_denied(self):
        with patch(
            MODULE + ".record_identity_check"
        ) as identity, patch(
            MODULE + ".record_qualification_check"
        ) as qualification:

            for endpoint, payload in (
                ("/identity", self.identity),
                ("/qualifications", self.qualification),
            ):
                response = self.post(
                    endpoint,
                    payload,
                    origin="https://example.invalid",
                )

                self.assertEqual(response.status_code, 403)

            identity.assert_not_called()
            qualification.assert_not_called()

    def test_unauthorized_access(self):
        for status in (401, 403):
            def deny():
                raise HTTPException(status_code=status)

            self.app.dependency_overrides[
                require_administrator
            ] = deny

            with patch(
                MODULE + ".get_review_details"
            ) as details, patch(
                MODULE + ".record_identity_check"
            ) as identity, patch(
                MODULE + ".record_qualification_check"
            ) as qualification:

                self.assertEqual(
                    self.client.get(
                        BASE + "/requirements"
                    ).status_code,
                    status,
                )

                self.assertEqual(
                    self.post(
                        "/identity",
                        self.identity,
                    ).status_code,
                    status,
                )

                self.assertEqual(
                    self.post(
                        "/qualifications",
                        self.qualification,
                    ).status_code,
                    status,
                )

                details.assert_not_called()
                identity.assert_not_called()
                qualification.assert_not_called()


if __name__ == "__main__":
    unittest.main()
