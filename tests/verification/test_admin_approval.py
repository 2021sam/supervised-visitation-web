"""Integration tests for the private administrative approval CLI."""

import json
import unittest

from contextlib import redirect_stdout, redirect_stderr
from io import StringIO
from unittest.mock import patch

from backend.verification.admin import main

import test_application_approval as fixtures


class AdminApprovalTests(unittest.TestCase):

    def setUp(self):
        self.fixture = fixtures.ApplicationApprovalTests()
        self.addCleanup(self.fixture.doCleanups)
        self.fixture.setUp()

    def run_approval(self, **overrides):
        options = {
            "--revision": "1",
            "--method": self.fixture.method,
            "--reviewed-by": "administrator",
            "--notes": "All verification requirements satisfied.",
        }

        for key, value in overrides.items():
            options["--" + key.replace("_", "-")] = value

        arguments = [
            "--database",
            str(self.fixture.path),
            "approve",
            str(self.fixture.vid),
        ]

        for key, value in options.items():
            if value is not None:
                arguments.extend([key, str(value)])

        stdout = StringIO()
        stderr = StringIO()

        with patch.dict(
            "os.environ",
            {
                "VERIFICATION_STORAGE_PATH":
                    str(self.fixture.storage),
            },
        ):
            with redirect_stdout(stdout), redirect_stderr(stderr):
                code = main(arguments)

        return code, stdout.getvalue(), stderr.getvalue()

    def snapshot(self):
        return {
            table: self.fixture.rows(
                f"SELECT * FROM {table} ORDER BY rowid"
            )
            for table in (
                "provider_verifications",
                "verification_approvals",
                "verification_review_events",
                "verification_identity_checks",
                "verification_court_evidence",
                "verification_qualification_checks",
                "verification_documents",
                "registrations",
            )
        }

    def assert_approval_failure(self, expected_error=None, **options):
        before = self.snapshot()

        code, output, error = self.run_approval(**options)

        self.assertEqual(code, 1)
        self.assertEqual(output, "")
        self.assertTrue(error)

        if expected_error:
            self.assertIn(expected_error, error)

        self.assertEqual(self.snapshot(), before)

    def assert_approval_success(self, **options):
        code, output, error = self.run_approval(**options)

        self.assertEqual(code, 0, error)
        self.assertEqual(error, "")

        result = json.loads(output)

        self.assertEqual(result["status"], "approved")
        self.assertEqual(
            self.fixture.application()["status"],
            "approved",
        )
        self.assertEqual(len(self.fixture.approvals()), 1)
        self.assertEqual(len(self.fixture.approval_events()), 1)

        return result

    def test_court_directory_approval(self):
        self.fixture.ready("court_directory")

        result = self.assert_approval_success()

        self.assertEqual(
            result["verification_method"],
            "court_directory",
        )
        self.assertEqual(
            result["verified_source_url"],
            fixtures.SOURCE_URL,
        )
        self.assertIsNotNone(result["court_evidence_id"])
        self.assertEqual(result["credential_evidence"], [])

    def test_manual_credential_approval(self):
        self.fixture.ready("credential_review")

        result = self.assert_approval_success()

        self.assertEqual(
            result["verification_method"],
            "credential_review",
        )
        self.assertIsNone(result["court_evidence_id"])
        self.assertEqual(len(result["credential_evidence"]), 4)

    def test_approval_preserves_evidence_snapshot(self):
        self.fixture.ready("credential_review")

        result = self.assert_approval_success()
        approval = self.fixture.approvals()[0]

        self.assertEqual(
            approval["identity_check_id"],
            result["identity_check_id"],
        )
        self.assertEqual(
            json.loads(approval["qualification_evidence_json"]),
            result["qualification_evidence"],
        )
        self.assertEqual(
            json.loads(approval["credential_evidence_json"]),
            result["credential_evidence"],
        )
        self.assertEqual(
            approval["approval_event_id"],
            result["event_id"],
        )

    def test_missing_identity(self):
        self.fixture.prepare()
        self.fixture.court()
        self.fixture.qualifications()

        self.assert_approval_failure(
            "Successful identity verification is required"
        )

    def test_missing_court_evidence(self):
        self.fixture.prepare()
        self.fixture.identity()
        self.fixture.qualifications()

        self.assert_approval_failure(
            "Confirmed official court directory evidence is required"
        )

    def test_missing_qualifications(self):
        self.fixture.prepare()
        self.fixture.identity()
        self.fixture.court()

        self.assert_approval_failure(
            "Missing qualification confirmation"
        )

    def test_failed_qualification(self):
        self.fixture.ready()

        self.fixture.qualification(
            "trustline_registration",
            status="failed",
        )

        self.assert_approval_failure(
            "Qualification is not confirmed"
        )

    def test_expired_qualification(self):
        self.fixture.ready()

        self.fixture.execute("""
            UPDATE verification_qualification_checks
            SET valid_until = '2000-01-01'
            WHERE qualification_type = 'trustline_registration'
        """)

        self.assert_approval_failure(
            "Qualification has expired"
        )

    def test_pending_credentials(self):
        self.fixture.prepare("credential_review")
        self.fixture.identity()
        self.fixture.qualifications()

        self.assert_approval_failure(
            "Accepted credential documents are required"
        )

    def test_tampered_credential(self):
        self.fixture.ready("credential_review")

        document = self.fixture.documents()[0]
        path = self.fixture.storage / document["storage_key"]

        data = bytearray(path.read_bytes())
        data[-1] ^= 1
        path.write_bytes(data)

        self.assert_approval_failure()

    def test_missing_credential_file(self):
        self.fixture.ready("credential_review")

        document = self.fixture.documents()[0]

        (
            self.fixture.storage / document["storage_key"]
        ).unlink()

        self.assert_approval_failure()

    def test_stale_revision(self):
        self.fixture.ready()

        self.assert_approval_failure(
            "submission revision has changed",
            revision=2,
        )

    def test_wrong_verification_method(self):
        self.fixture.ready()

        self.assert_approval_failure(
            "Application is not using manual credential review",
            method="credential_review",
        )

    def test_duplicate_approval(self):
        self.fixture.ready()

        self.assert_approval_success()

        self.assert_approval_failure(
            "Application must be pending review"
        )

    def test_empty_reviewer(self):
        self.fixture.ready()

        self.assert_approval_failure(
            "Reviewer identification is required",
            reviewed_by="   ",
        )

    def test_optional_approval_notes(self):
        self.fixture.ready()

        self.assert_approval_success(notes=None)

        self.assertIsNone(
            self.fixture.application()["review_notes"]
        )

    def test_approval_does_not_publish(self):
        self.fixture.ready()

        before = self.snapshot()["registrations"]

        self.assert_approval_success()

        after = self.snapshot()["registrations"]

        self.assertEqual(after, before)
        self.assertEqual(after[0]["status"], "hidden")

    def test_required_arguments(self):
        self.fixture.ready()

        before = self.snapshot()

        for field in ("revision", "method", "reviewed_by"):
            with self.subTest(field=field):
                with self.assertRaises(SystemExit) as result:
                    self.run_approval(**{field: None})

                self.assertEqual(result.exception.code, 2)

        self.assertEqual(self.snapshot(), before)

    def test_atomic_approval_rollback(self):
        self.fixture.ready()

        self.fixture.execute("""
            CREATE TRIGGER block_cli_approval
            BEFORE INSERT ON verification_approvals
            BEGIN
                SELECT RAISE(
                    ABORT,
                    'Simulated CLI approval failure'
                );
            END
        """)

        self.assert_approval_failure(
            "Simulated CLI approval failure"
        )


if __name__ == "__main__":
    unittest.main()
