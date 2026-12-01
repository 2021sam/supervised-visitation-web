"""Integration tests for submission-specific verification evidence."""

import tempfile
import unittest

from pathlib import Path
from contextlib import closing

from backend.registration.database import connect, initialize
from backend.registration.profiles import save_profile

from backend.verification.applications import save_application
from backend.verification.submission import submit_application
from backend.verification.application_review import review_application
from backend.verification.identity import record_identity_check
from backend.verification.court_evidence import record_court_evidence
from backend.verification.qualifications import record_qualification_check
from backend.verification.review_queue import get_review_details


EMAIL = "provider@example.invalid"


class SubmissionEvidenceTests(unittest.TestCase):

    def setUp(self):
        self.revision = 1
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)

        self.path = Path(temp.name) / "registration.db"
        initialize(self.path)

        save_profile(
            EMAIL,
            {
                "first_name": "Example",
                "last_name": "Provider",
                "provider_type": "individual",
                "phone": "9255550100",
                "zip_code": "94506",
                "city": "Danville",
                "state_code": "CA",
                "county": "Contra Costa",
            },
            database_path=self.path,
        )

        save_application(
            EMAIL,
            "yes",
            "CA",
            database_path=self.path,
        )

        submit_application(EMAIL, self.path)

        with closing(connect(self.path)) as db:
            self.vid = db.execute("""
                SELECT verification_id
                FROM provider_verifications
                WHERE account_email = ?
            """, (EMAIL,)).fetchone()["verification_id"]

    def details(self):
        return get_review_details(
            self.vid,
            self.path,
        )

    def identity(self):
        return record_identity_check(
            self.vid,
            expected_submission_revision=self.revision,
            status="verified",
            reviewed_by="administrator",
            review_notes="Identity reviewed.",
            verified_first_name="Example",
            verified_last_name="Provider",
            database_path=self.path,
        )

    def court(self):
        return record_court_evidence(
            self.vid,
            expected_submission_revision=self.revision,
            court_name="Example Superior Court",
            state_code="CA",
            county="Contra Costa",
            source_url=(
                "https://court.example.invalid/providers.pdf"
            ),
            authorized_host="court.example.invalid",
            content_sha256="a" * 64,
            listed_name="Example Provider",
            listed_email=EMAIL,
            extraction_method="docling",
            reviewed_by="administrator",
            review_notes="Official directory reviewed.",
            database_path=self.path,
        )

    def qualification(self):
        return record_qualification_check(
            self.vid,
            expected_submission_revision=self.revision,
            qualification_type="professional_training",
            status="confirmed",
            reviewed_by="administrator",
            review_notes="Professional training reviewed.",
            evidence_reference="Example training certificate",
            database_path=self.path,
        )

    def record_all(self):
        return (
            self.identity(),
            self.court(),
            self.qualification(),
        )

    def resubmit(self):
        review_application(
            self.vid,
            "additional_information_required",
            "administrator",
            "Additional information required.",
            expected_submission_revision=self.revision,
            database_path=self.path,
        )

        submit_application(EMAIL, self.path)
        self.revision += 1


    def assert_stale_decision_rejected(self, operation):
        self.resubmit()

        before = self.details()

        self.assertEqual(
            before["application"]["submission_revision"],
            2,
        )

        self.assertEqual(
            before["application"]["status"],
            "pending",
        )

        # Simulate an administrator still reviewing revision 1.
        self.revision = 1

        try:
            with self.assertRaisesRegex(
                ValueError,
                "submission revision has changed",
            ):
                operation()
        finally:
            self.revision = 2

        self.assertEqual(self.details(), before)

    def test_stale_identity_decision_rejected(self):
        self.assert_stale_decision_rejected(self.identity)

        result = self.identity()

        self.assertEqual(
            result["submission_revision"],
            2,
        )

    def test_stale_court_decision_rejected(self):
        self.assert_stale_decision_rejected(self.court)

        result = self.court()

        self.assertEqual(
            result["submission_revision"],
            2,
        )

    def test_stale_qualification_decision_rejected(self):
        self.assert_stale_decision_rejected(
            self.qualification
        )

        result = self.qualification()

        self.assertEqual(
            result["submission_revision"],
            2,
        )

    def test_stale_information_request_rejected(self):
        self.assert_stale_decision_rejected(
            self.resubmit
        )

    def test_stale_application_rejection_blocked(self):
        def reject():
            return review_application(
                self.vid,
                "rejected",
                "administrator",
                "Application reviewed.",
                expected_submission_revision=self.revision,
                database_path=self.path,
            )

        self.assert_stale_decision_rejected(reject)

    def test_first_submission_revision(self):
        self.assertEqual(
            self.details()["application"]["submission_revision"],
            1,
        )

    def test_identity_revision_one(self):
        self.assertEqual(
            self.identity()["submission_revision"],
            1,
        )

    def test_court_revision_one(self):
        self.assertEqual(
            self.court()["submission_revision"],
            1,
        )

    def test_qualification_revision_one(self):
        self.assertEqual(
            self.qualification()["submission_revision"],
            1,
        )

    def test_resubmission_revision_two(self):
        self.resubmit()

        self.assertEqual(
            self.details()["application"]["submission_revision"],
            2,
        )

    def test_identity_revision_two(self):
        self.identity()
        self.resubmit()

        self.assertEqual(
            self.identity()["submission_revision"],
            2,
        )

    def test_court_revision_two(self):
        self.court()
        self.resubmit()

        self.assertEqual(
            self.court()["submission_revision"],
            2,
        )

    def test_qualification_revision_two(self):
        self.qualification()
        self.resubmit()

        self.assertEqual(
            self.qualification()["submission_revision"],
            2,
        )

    def test_historical_evidence_preserved(self):
        self.record_all()
        self.resubmit()
        self.record_all()

        details = self.details()

        for key in (
            "identity_checks",
            "court_evidence",
            "qualification_checks",
        ):
            with self.subTest(evidence=key):
                self.assertEqual(
                    [
                        row["submission_revision"]
                        for row in details[key]
                    ],
                    [1, 2],
                )

    def test_resubmission_does_not_relabel_old_evidence(self):
        self.record_all()
        self.resubmit()

        details = self.details()

        self.assertEqual(
            details["application"]["submission_revision"],
            2,
        )

        for key in (
            "identity_checks",
            "court_evidence",
            "qualification_checks",
        ):
            with self.subTest(evidence=key):
                self.assertEqual(
                    [
                        row["submission_revision"]
                        for row in details[key]
                    ],
                    [1],
                )

    def test_latest_evidence_revision(self):
        self.record_all()
        self.resubmit()
        self.record_all()

        details = self.details()

        self.assertEqual(
            details["latest_identity_check"][
                "submission_revision"
            ],
            2,
        )

        self.assertEqual(
            details["latest_qualification_checks"][
                "professional_training"
            ]["submission_revision"],
            2,
        )

        self.assertEqual(
            details["court_evidence"][-1][
                "submission_revision"
            ],
            2,
        )

    def test_third_submission_revision(self):
        self.record_all()
        self.resubmit()
        self.record_all()
        self.resubmit()

        for evidence in self.record_all():
            self.assertEqual(
                evidence["submission_revision"],
                3,
            )

    def test_duplicate_submission_preserves_revision(self):
        before = self.details()

        with self.assertRaises(ValueError):
            submit_application(EMAIL, self.path)

        self.assertEqual(self.details(), before)

    def test_no_automatic_approval_or_publication(self):
        self.record_all()
        self.resubmit()
        self.record_all()

        details = self.details()

        self.assertEqual(
            details["application"]["status"],
            "pending",
        )

        self.assertIsNone(
            details["application"]["approved_at"],
        )

        self.assertEqual(
            details["profile"]["status"],
            "hidden",
        )


if __name__ == "__main__":
    unittest.main()
