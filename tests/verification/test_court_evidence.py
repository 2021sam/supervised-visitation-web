"""Tests for private administrative court directory evidence."""

import tempfile
import unittest

from pathlib import Path
from contextlib import closing

from backend.registration.database import (
    initialize,
    connect,
)

from backend.verification.court_evidence import (
    record_court_evidence,
    list_court_evidence,
)


EMAIL = "provider@example.invalid"
PHONE = "9255550100"
HOST = "court.example.invalid"
URL = f"https://{HOST}/providers.pdf"


class CourtEvidenceTests(unittest.TestCase):

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)

        self.database = Path(temp.name) / "registration.db"

        initialize(self.database)

        with closing(connect(self.database)) as db:
            with db:
                db.execute("""
                    INSERT INTO registrations (
                        account_email,
                        first_name,
                        last_name,
                        provider_type,
                        phone,
                        email,
                        state_code,
                        email_verified_at
                    )
                    VALUES (
                        ?, 'Example', 'Provider',
                        'individual', ?, ?, 'CA',
                        CURRENT_TIMESTAMP
                    )
                """, (EMAIL, PHONE, EMAIL))

                cursor = db.execute("""
                    INSERT INTO provider_verifications (
                        account_email,
                        court_listed,
                        state_code,
                        status,
                        submission_revision
                    )
                    VALUES (?, 'yes', 'CA', 'pending', 1)
                """, (EMAIL,))

                self.verification_id = cursor.lastrowid

        self.defaults = {
            "expected_submission_revision": 1,
            "court_name": "Example Superior Court",
            "state_code": "CA",
            "county": "Example County",
            "source_url": URL,
            "authorized_host": HOST,
            "content_sha256": "a" * 64,
            "listed_name": "Example Provider",
            "listed_phone": PHONE,
            "listed_email": EMAIL,
            "extraction_method": "docling",
            "reviewed_by": "test-reviewer",
            "review_notes": "Official court listing reviewed.",
            "database_path": self.database,
        }

    def record(self, **overrides):
        return record_court_evidence(
            self.verification_id,
            **{**self.defaults, **overrides},
        )

    def evidence(self):
        return list_court_evidence(
            self.verification_id,
            self.database,
        )

    def update_application(self, **values):
        allowed = {"status", "court_listed", "state_code"}

        assert set(values) <= allowed

        assignments = ", ".join(
            f"{key} = ?" for key in values
        )

        with closing(connect(self.database)) as db:
            with db:
                db.execute(
                    f"""
                    UPDATE provider_verifications
                    SET {assignments}
                    WHERE verification_id = ?
                    """,
                    (*values.values(), self.verification_id),
                )

    def update_profile(self, **values):
        allowed = {
            "status",
            "state_code",
            "phone_verified_at",
            "email_verified_at",
        }

        assert set(values) <= allowed

        assignments = ", ".join(
            f"{key} = ?" for key in values
        )

        with closing(connect(self.database)) as db:
            with db:
                db.execute(
                    f"""
                    UPDATE registrations
                    SET {assignments}
                    WHERE account_email = ?
                    """,
                    (*values.values(), EMAIL),
                )

    def test_successful_court_confirmation(self):
        result = self.record()

        self.assertEqual(
            result["verification_id"],
            self.verification_id,
        )

        self.assertEqual(result["source_url"], URL)
        self.assertEqual(result["content_sha256"], "a" * 64)
        self.assertEqual(result["reviewed_by"], "test-reviewer")
        self.assertTrue(result["confirmed_at"])

        self.assertEqual(len(self.evidence()), 1)

    def test_verified_account_email_match(self):
        result = self.record(listed_phone=None)

        self.assertIn(
            "verified_account_email",
            result["matching_evidence"],
        )

    def test_verified_phone_match(self):
        self.update_profile(
            phone_verified_at="2026-11-30 12:00:00",
        )

        result = self.record(listed_email=None)

        self.assertIn(
            "verified_phone",
            result["matching_evidence"],
        )

    def test_unverified_phone_is_supporting_evidence(self):
        result = self.record(listed_email=None)

        self.assertIn(
            "unverified_phone",
            result["matching_evidence"],
        )

        self.assertNotIn(
            "verified_phone",
            result["matching_evidence"],
        )

    def test_normalized_provider_name(self):
        result = self.record(
            listed_name="  EXAMPLE   PROVIDER  ",
        )

        self.assertTrue(result["matching_evidence"])

    def test_normalized_phone_match(self):
        result = self.record(
            listed_phone="+1 (925) 555-0100",
            listed_email=None,
        )

        self.assertIn(
            "unverified_phone",
            result["matching_evidence"],
        )

    def test_mismatched_provider_name_rejected(self):
        with self.assertRaisesRegex(
            ValueError,
            "does not match provider identity",
        ):
            self.record(listed_name="Different Provider")

        self.assertEqual(self.evidence(), [])

    def test_mismatched_contact_information_rejected(self):
        with self.assertRaisesRegex(
            ValueError,
            "does not match provider identity",
        ):
            self.record(
                listed_phone="4155550100",
                listed_email="different@example.invalid",
            )

        self.assertEqual(self.evidence(), [])

    def test_missing_contact_information_rejected(self):
        with self.assertRaisesRegex(
            ValueError,
            "Listed phone or email is required",
        ):
            self.record(
                listed_phone=None,
                listed_email=None,
            )

        self.assertEqual(self.evidence(), [])

    def test_unknown_application_rejected(self):
        with self.assertRaisesRegex(
            ValueError,
            "application not found",
        ):
            record_court_evidence(
                999999,
                **self.defaults,
            )

    def test_nonpending_application_rejected(self):
        for status in (
            "draft",
            "approved",
            "additional_information_required",
            "rejected",
            "revoked",
        ):
            with self.subTest(status=status):
                self.update_application(status=status)

                with self.assertRaisesRegex(
                    ValueError,
                    "must be pending review",
                ):
                    self.record()

        self.assertEqual(self.evidence(), [])

    def test_manual_credential_path_rejected(self):
        self.update_application(court_listed="no")

        with self.assertRaisesRegex(
            ValueError,
            "not using court directory review",
        ):
            self.record()

        self.assertEqual(self.evidence(), [])

    def test_unsure_path_supported(self):
        self.update_application(court_listed="unsure")

        result = self.record()

        self.assertTrue(result["evidence_id"])

    def test_application_state_mismatch_rejected(self):
        with self.assertRaisesRegex(
            ValueError,
            "does not match application",
        ):
            self.record(state_code="NV")

        self.assertEqual(self.evidence(), [])

    def test_profile_state_mismatch_rejected(self):
        self.update_profile(state_code="NV")

        with self.assertRaisesRegex(
            ValueError,
            "does not match provider profile",
        ):
            self.record()

        self.assertEqual(self.evidence(), [])

    def test_deleted_profile_rejected(self):
        self.update_profile(status="deleted")

        with self.assertRaisesRegex(
            ValueError,
            "Provider profile not found",
        ):
            self.record()

        self.assertEqual(self.evidence(), [])

    def test_unauthorized_sources_rejected(self):
        for url in (
            f"http://{HOST}/providers.pdf",
            f"https://{HOST}:8080/providers.pdf",
            f"https://user:password@{HOST}/providers.pdf",
            f"https://{HOST}/providers.pdf#fragment",
            f"https://{HOST}/provider list.pdf",
            "https://external.example.invalid/providers.pdf",
        ):
            with self.subTest(url=url):
                with self.assertRaises(ValueError):
                    self.record(source_url=url)

        self.assertEqual(self.evidence(), [])

    def test_invalid_document_fingerprint_rejected(self):
        for digest in (
            "",
            "a" * 63,
            "z" * 64,
            "A" * 64,
        ):
            with self.subTest(digest=digest):
                with self.assertRaisesRegex(
                    ValueError,
                    "Invalid document fingerprint",
                ):
                    self.record(content_sha256=digest)

        self.assertEqual(self.evidence(), [])

    def test_automated_extraction_requires_fingerprint(self):
        for method in ("docling", "html"):
            with self.subTest(method=method):
                with self.assertRaisesRegex(
                    ValueError,
                    "Document fingerprint is required",
                ):
                    self.record(
                        extraction_method=method,
                        content_sha256=None,
                    )

        self.assertEqual(self.evidence(), [])

    def test_manual_confirmation_without_fingerprint(self):
        result = self.record(
            extraction_method="manual",
            content_sha256=None,
        )

        self.assertEqual(
            result["extraction_method"],
            "manual",
        )

        self.assertIsNone(result["content_sha256"])

    def test_html_confirmation_supported(self):
        result = self.record(extraction_method="html")

        self.assertEqual(
            result["extraction_method"],
            "html",
        )

    def test_invalid_extraction_method_rejected(self):
        with self.assertRaisesRegex(
            ValueError,
            "Invalid extraction method",
        ):
            self.record(extraction_method="unsupported")

        self.assertEqual(self.evidence(), [])

    def test_required_review_fields(self):
        for field in (
            "court_name",
            "listed_name",
            "reviewed_by",
            "review_notes",
            "authorized_host",
        ):
            with self.subTest(field=field):
                with self.assertRaises(ValueError):
                    self.record(**{field: " "})

        self.assertEqual(self.evidence(), [])

    def test_historical_evidence_preserved(self):
        first = self.record()

        second = self.record(
            content_sha256="b" * 64,
            review_notes="Subsequent directory review.",
        )

        rows = self.evidence()

        self.assertEqual(len(rows), 2)

        self.assertEqual(
            rows[0]["evidence_id"],
            first["evidence_id"],
        )

        self.assertEqual(
            rows[1]["evidence_id"],
            second["evidence_id"],
        )

        self.assertEqual(rows[0]["content_sha256"], "a" * 64)
        self.assertEqual(rows[1]["content_sha256"], "b" * 64)

    def test_evidence_isolated_by_application(self):
        self.record()

        self.assertEqual(
            list_court_evidence(
                999999,
                self.database,
            ),
            [],
        )

    def test_confirmation_does_not_approve_or_publish(self):
        self.record()

        with closing(connect(self.database)) as db:
            application = db.execute("""
                SELECT status, approved_at
                FROM provider_verifications
                WHERE verification_id = ?
            """, (self.verification_id,)).fetchone()

            profile = db.execute("""
                SELECT status
                FROM registrations
                WHERE account_email = ?
            """, (EMAIL,)).fetchone()

        self.assertEqual(application["status"], "pending")
        self.assertIsNone(application["approved_at"])
        self.assertEqual(profile["status"], "hidden")

    def test_failed_confirmation_preserves_existing_evidence(self):
        first = self.record()

        with self.assertRaises(ValueError):
            self.record(listed_name="Different Provider")

        rows = self.evidence()

        self.assertEqual(len(rows), 1)

        self.assertEqual(
            rows[0]["evidence_id"],
            first["evidence_id"],
        )


if __name__ == "__main__":
    unittest.main()
