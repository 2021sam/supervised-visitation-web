import unittest
from unittest.mock import patch
from contextlib import closing

from test_court_evidence import (
    CourtEvidenceTests,
    EMAIL,
    PHONE,
    URL,
)

from backend.registration.database import connect
from backend.verification.applications import get_application
from backend.verification.automatic_confirmation import (
    confirm_saved_directory,
)


class AutomaticConfirmationTests(unittest.TestCase):

    def setUp(self):
        fixture = CourtEvidenceTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)

        self.database = fixture.database
        self.fixture = fixture

        with closing(connect(self.database)) as db, db:
            db.execute("""
                UPDATE registrations
                SET county = 'Example County'
                WHERE account_email = ?
            """, (EMAIL,))

            db.execute("""
                UPDATE provider_verifications
                SET court_directory_url = ?,
                    submitted_at = CURRENT_TIMESTAMP
                WHERE account_email = ?
            """, (URL, EMAIL))

        self.candidate = {
            "name": "Example Provider",
            "phone": PHONE,
            "email": EMAIL,
            "county": "Example County",
            "state_code": "CA",
            "source_url": URL,
            "result_id": 1,
        }

        self.document = {
            "source_url": URL,
            "content_sha256": "a" * 64,
            "extraction_method": "docling",
        }

    def test_registry_confirmation(self):
        with patch(
            "backend.verification.automatic_confirmation.find_acquisition_candidates",
            return_value=[self.candidate],
        ), patch(
            "backend.verification.automatic_confirmation.registry_document_evidence",
            return_value=self.document,
        ), patch(
            "backend.verification.automatic_confirmation.extract_submitted_directory",
        ) as extract:

            result = confirm_saved_directory(
                EMAIL, URL, self.database
            )

            extract.assert_not_called()

        self.assertIsNotNone(result)
        self.assertEqual(result["reviewed_by"], "automatic")
        self.assertEqual(len(self.fixture.evidence()), 1)

        application = get_application(EMAIL, self.database)
        self.assertTrue(application["court_confirmed"])
        self.assertEqual(application["status"], "pending")

    def test_url_confirmation(self):
        extracted = {
            **self.document,
            "directory_validated": True,
            "county": "Example County",
            "state_code": "CA",
            "normalized_records": [{
                "name": "Example Provider",
                "contact": {
                    "phones": [PHONE],
                    "emails": [EMAIL],
                },
            }],
        }

        with patch(
            "backend.verification.automatic_confirmation.find_acquisition_candidates",
            return_value=[],
        ), patch(
            "backend.verification.automatic_confirmation.extract_submitted_directory",
            return_value=extracted,
        ):
            result = confirm_saved_directory(
                EMAIL, URL, self.database
            )

        self.assertIsNotNone(result)
        self.assertTrue(
            get_application(EMAIL, self.database)["court_confirmed"]
        )

    def test_no_match(self):
        with patch(
            "backend.verification.automatic_confirmation.find_acquisition_candidates",
            return_value=[],
        ), patch(
            "backend.verification.automatic_confirmation.extract_submitted_directory",
            return_value={"status": "manual_review"},
        ):
            result = confirm_saved_directory(
                EMAIL, URL, self.database
            )

        self.assertIsNone(result)
        self.assertEqual(self.fixture.evidence(), [])

    def test_changed_url(self):
        result = confirm_saved_directory(
            EMAIL,
            "https://court.example.invalid/different.pdf",
            self.database,
        )

        self.assertIsNone(result)
        self.assertEqual(self.fixture.evidence(), [])
