"""Tests for professional verification application submission."""

import tempfile
import unittest

from contextlib import closing
from io import BytesIO
from pathlib import Path

from PIL import Image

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
from backend.verification.documents import save_document
from backend.verification.requirements import (
    CALIFORNIA_DOCUMENTS,
)
from backend.verification.submission import submit_application


class VerificationSubmissionTests(unittest.TestCase):

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)

        root = Path(temp.name)

        self.database_path = root / "registration.db"
        self.storage_path = root / "credentials"
        self.email = "provider@example.invalid"

        initialize_registration(self.database_path)
        initialize(self.database_path)

        output = BytesIO()
        Image.new("RGB", (100, 100), "white").save(
            output,
            format="PNG",
        )
        self.document = output.getvalue()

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

    def upload_credentials(self, exclude=None):
        for document_type in CALIFORNIA_DOCUMENTS:
            if document_type == exclude:
                continue

            save_document(
                self.email,
                document_type,
                self.document,
                database_path=self.database_path,
                storage_path=self.storage_path,
            )

    def set_status(self, status):
        with closing(connect(self.database_path)) as db, db:
            db.execute("""
                UPDATE provider_verifications
                SET status = ?
                WHERE account_email = ?
            """, (status, self.email))

    def submit(self, email=None):
        return submit_application(
            email or self.email,
            database_path=self.database_path,
        )

    def test_application_required(self):
        self.create_profile()

        with self.assertRaisesRegex(
            ValueError,
            "Save your verification selection first",
        ):
            self.submit()

    def test_profile_required(self):
        self.create_application()

        with self.assertRaisesRegex(
            ValueError,
            "Save your provider profile first",
        ):
            self.submit()

    def test_incomplete_profile_rejected(self):
        self.create_profile(first_name="")
        self.create_application()

        with self.assertRaisesRegex(
            ValueError,
            "first name",
        ):
            self.submit()

    def test_agency_requires_business_name(self):
        self.create_profile(provider_type="agency")
        self.create_application()

        with self.assertRaisesRegex(
            ValueError,
            "business name",
        ):
            self.submit()

    def test_state_mismatch_rejected(self):
        self.create_profile()
        self.create_application(state="OR")

        with self.assertRaisesRegex(
            ValueError,
            "verification state must match",
        ):
            self.submit()

    def test_court_listed_without_url(self):
        self.create_profile()
        self.create_application()

        result = self.submit()

        self.assertEqual(result["status"], "pending")
        self.assertIsNone(result["court_directory_url"])
        self.assertIsNotNone(result["submitted_at"])

    def test_unsure_path(self):
        self.create_profile()
        self.create_application(pathway="unsure")

        self.assertEqual(
            self.submit()["status"],
            "pending",
        )

    def test_manual_path_requires_credentials(self):
        self.create_profile()
        self.create_application(pathway="no")

        with self.assertRaisesRegex(
            ValueError,
            "Upload the following credential documents",
        ):
            self.submit()

    def test_missing_one_credential(self):
        self.create_profile()
        self.create_application(pathway="no")

        self.upload_credentials(
            exclude="professional_training",
        )

        with self.assertRaisesRegex(
            ValueError,
            "professional training",
        ):
            self.submit()

    def test_complete_manual_path(self):
        self.create_profile()
        self.create_application(pathway="no")
        self.upload_credentials()

        self.assertEqual(
            self.submit()["status"],
            "pending",
        )

    def test_rejected_credential_blocks_submission(self):
        self.create_profile()
        self.create_application(pathway="no")
        self.upload_credentials()

        with closing(connect(self.database_path)) as db, db:
            db.execute("""
                UPDATE verification_documents
                SET status = 'rejected'
                WHERE document_type = 'professional_training'
            """)

        with self.assertRaisesRegex(
            ValueError,
            "professional training",
        ):
            self.submit()

    def test_accepted_credentials_allow_submission(self):
        self.create_profile()
        self.create_application(pathway="no")
        self.upload_credentials()

        with closing(connect(self.database_path)) as db, db:
            db.execute("""
                UPDATE verification_documents
                SET status = 'accepted'
            """)

        self.assertEqual(
            self.submit()["status"],
            "pending",
        )

    def test_other_state_individual_review(self):
        self.create_profile(
            state_code="OR",
            county="Jackson",
            zip_code="97530",
        )

        self.create_application(
            pathway="no",
            state="OR",
        )

        self.assertEqual(
            self.submit()["status"],
            "pending",
        )

    def test_duplicate_submission_rejected(self):
        self.create_profile()
        self.create_application()
        self.submit()

        with self.assertRaisesRegex(
            ValueError,
            "cannot be submitted",
        ):
            self.submit()

    def test_locked_statuses(self):
        self.create_profile()
        self.create_application()

        for status in (
            "pending",
            "approved",
            "rejected",
            "revoked",
        ):
            with self.subTest(status=status):
                self.set_status(status)

                with self.assertRaisesRegex(
                    ValueError,
                    "cannot be submitted",
                ):
                    self.submit()

    def test_additional_information_resubmission(self):
        self.create_profile()
        self.create_application()
        self.set_status("additional_information_required")

        self.assertEqual(
            self.submit()["status"],
            "pending",
        )

    def test_deleted_profile_rejected(self):
        self.create_profile()
        self.create_application()

        with closing(connect(self.database_path)) as db, db:
            db.execute("""
                UPDATE registrations
                SET status = 'deleted'
                WHERE account_email = ?
            """, (self.email,))

        with self.assertRaisesRegex(
            ValueError,
            "profile has been deleted",
        ):
            self.submit()

    def test_failed_submission_remains_draft(self):
        self.create_profile()
        self.create_application(pathway="no")

        with self.assertRaises(ValueError):
            self.submit()

        application = get_application(
            self.email,
            self.database_path,
        )

        self.assertEqual(application["status"], "draft")
        self.assertIsNone(application["submitted_at"])

    def test_account_isolation(self):
        other = "other@example.invalid"

        self.create_profile()
        self.create_application()

        self.create_profile(email=other)
        self.create_application(email=other)

        self.submit()

        application = get_application(
            other,
            self.database_path,
        )

        self.assertEqual(application["status"], "draft")

    def test_submission_does_not_publish(self):
        self.create_profile()
        self.create_application()

        result = self.submit()

        self.assertEqual(result["status"], "pending")
        self.assertIsNone(result["approved_at"])

        with closing(connect(self.database_path)) as db:
            profile = db.execute("""
                SELECT status
                FROM registrations
                WHERE account_email = ?
            """, (self.email,)).fetchone()

        self.assertEqual(profile["status"], "hidden")


if __name__ == "__main__":
    unittest.main()
