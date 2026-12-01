"""Tests for private court directory verification endpoints."""

import os
import sqlite3
import unittest

from unittest.mock import patch

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from backend.api.administrator_court import router
from backend.administration.authorization import (
    require_administrator,
)


MODULE = "backend.api.administrator_court"
ORIGIN = "https://supervisedvisitproviders.com"
EMAIL = "admin@example.invalid"
BASE = "/api/admin/applications/1"


class AdministratorCourtTests(unittest.TestCase):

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

        self.payload = {
            "expected_submission_revision": 1,
            "court_name": "Example Superior Court",
            "state_code": "CA",
            "county": "Example",
            "source_url": "https://court.example.invalid/providers.pdf",
            "authorized_host": "court.example.invalid",
            "listed_name": "Example Provider",
            "listed_phone": "555-0100",
            "listed_email": None,
            "review_notes": "Official court listing manually reviewed.",
        }

    def post(self, origin=ORIGIN):
        return self.client.post(
            BASE + "/court-evidence",
            json=self.payload,
            headers={"Origin": origin},
        )

    def test_candidates(self):
        result = {
            "verification_id": 1,
            "status": "unverified_candidates",
            "candidate_count": 1,
            "candidates": [
                {"name": "Example Provider"}
            ],
        }

        with patch(
            MODULE + ".get_review_candidates",
            return_value=result,
        ) as service:
            response = self.client.get(
                BASE + "/candidates"
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), result)
        self.assertEqual(
            response.headers["cache-control"],
            "no-store",
        )
        service.assert_called_once_with(1)

    def test_no_candidates(self):
        result = {
            "verification_id": 1,
            "status": "unverified_candidates",
            "candidate_count": 0,
            "candidates": [],
        }

        with patch(
            MODULE + ".get_review_candidates",
            return_value=result,
        ):
            response = self.client.get(
                BASE + "/candidates"
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json()["candidate_count"],
            0,
        )

    def test_registry_unavailable(self):
        with patch(
            MODULE + ".get_review_candidates",
            side_effect=sqlite3.OperationalError(
                "Database unavailable"
            ),
        ):
            response = self.client.get(
                BASE + "/candidates"
            )

        self.assertEqual(response.status_code, 503)

    def test_invalid_candidate_request(self):
        with patch(
            MODULE + ".get_review_candidates",
            side_effect=ValueError(
                "Application is not using court directory review."
            ),
        ):
            response = self.client.get(
                BASE + "/candidates"
            )

        self.assertEqual(response.status_code, 422)

    def test_record_court_evidence(self):
        with patch(
            MODULE + ".record_court_evidence",
            return_value={"evidence_id": 1},
        ) as service:
            response = self.post()

        self.assertEqual(response.status_code, 200)

        service.assert_called_once_with(
            1,
            reviewed_by=EMAIL,
            extraction_method="manual",
            **self.payload,
        )

    def test_identity_mismatch_denied(self):
        with patch(
            MODULE + ".record_court_evidence",
            side_effect=ValueError(
                "Court listing does not match provider identity."
            ),
        ):
            response = self.post()

        self.assertEqual(response.status_code, 422)

    def test_invalid_revision_denied(self):
        self.payload["expected_submission_revision"] = 0

        with patch(
            MODULE + ".record_court_evidence"
        ) as service:
            response = self.post()

        self.assertEqual(response.status_code, 422)
        service.assert_not_called()

    def test_external_origin_denied(self):
        with patch(
            MODULE + ".record_court_evidence"
        ) as service:
            response = self.post(
                origin="https://example.invalid",
            )

        self.assertEqual(response.status_code, 403)
        service.assert_not_called()

    def test_unauthorized_access(self):
        for status in (401, 403):
            def deny():
                raise HTTPException(status_code=status)

            self.app.dependency_overrides[
                require_administrator
            ] = deny

            with patch(
                MODULE + ".get_review_candidates"
            ) as candidates, patch(
                MODULE + ".record_court_evidence"
            ) as evidence:

                self.assertEqual(
                    self.client.get(
                        BASE + "/candidates"
                    ).status_code,
                    status,
                )

                self.assertEqual(
                    self.post().status_code,
                    status,
                )

                candidates.assert_not_called()
                evidence.assert_not_called()


if __name__ == "__main__":
    unittest.main()
