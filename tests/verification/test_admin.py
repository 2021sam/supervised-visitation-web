"""Tests for the private verification administrative CLI."""

import json
import stat
import hashlib
import tempfile
import unittest

from contextlib import closing, redirect_stdout, redirect_stderr
from io import StringIO, BytesIO
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from backend.registration.database import connect, initialize
from backend.registration.profiles import save_profile

from backend.verification.admin import main
from backend.verification.documents import save_document
from backend.verification.applications import save_application
from backend.verification.submission import submit_application


EMAIL = "provider@example.invalid"


class AdminCLITests(unittest.TestCase):

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)

        self.root = Path(temp.name)
        self.path = self.root / "registration.db"

        initialize(self.path)

    def run_cli(self, *arguments, database=None):
        stdout = StringIO()
        stderr = StringIO()

        with redirect_stdout(stdout), redirect_stderr(stderr):
            code = main([
                "--database",
                str(database or self.path),
                *arguments,
            ])

        return code, stdout.getvalue(), stderr.getvalue()

    def create_application(self, submit=True):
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

        if submit:
            submit_application(EMAIL, self.path)

        with closing(connect(self.path)) as db:
            return db.execute("""
                SELECT verification_id
                FROM provider_verifications
                WHERE account_email = ?
            """, (EMAIL,)).fetchone()[0]


    def create_acquisition_source(self):
        source = self.root / "registry.db"

        with closing(connect(source)) as db, db:
            db.executescript("""
                CREATE TABLE courts (
                    court_id INTEGER PRIMARY KEY,
                    county TEXT,
                    court_url TEXT
                );

                CREATE TABLE search_results (
                    result_id INTEGER PRIMARY KEY,
                    court_id INTEGER,
                    url TEXT,
                    validated_at TEXT,
                    validation_status TEXT
                );

                CREATE TABLE supervisors (
                    supervisor_id INTEGER PRIMARY KEY,
                    court_id INTEGER,
                    result_id INTEGER,
                    name TEXT,
                    phone TEXT,
                    email TEXT
                );

                INSERT INTO courts VALUES (
                    1,
                    'Contra Costa',
                    'https://court.example.invalid'
                );

                INSERT INTO search_results VALUES (
                    1,
                    1,
                    'https://court.example.invalid/providers.pdf',
                    CURRENT_TIMESTAMP,
                    'VALIDATED'
                );

                INSERT INTO supervisors VALUES (
                    1,
                    1,
                    1,
                    'Example Provider',
                    '9255550100',
                    'provider@example.invalid'
                );
            """)

        return source

    def lookup_candidates(self, vid, source):
        return self.run_cli(
            "candidates",
            str(vid),
            "--source",
            str(source),
        )

    def test_candidate_lookup(self):
        vid = self.create_application()
        source = self.create_acquisition_source()

        code, output, error = self.lookup_candidates(
            vid, source
        )

        self.assertEqual(code, 0)
        self.assertEqual(error, "")

        result = json.loads(output)

        self.assertEqual(result["verification_id"], vid)
        self.assertEqual(result["candidate_count"], 1)
        self.assertEqual(
            result["status"],
            "unverified_candidates",
        )
        self.assertEqual(
            result["candidates"][0]["name"],
            "Example Provider",
        )

    def test_no_matching_candidates(self):
        vid = self.create_application()
        source = self.create_acquisition_source()

        with closing(connect(source)) as db, db:
            db.execute("""
                UPDATE supervisors
                SET name = 'Different Provider'
            """)

        code, output, error = self.lookup_candidates(
            vid, source
        )

        self.assertEqual(code, 0)
        self.assertEqual(error, "")

        result = json.loads(output)

        self.assertEqual(result["candidate_count"], 0)
        self.assertEqual(result["candidates"], [])

    def test_unvalidated_candidate_excluded(self):
        vid = self.create_application()
        source = self.create_acquisition_source()

        with closing(connect(source)) as db, db:
            db.execute("""
                UPDATE search_results
                SET validation_status = 'UNCONFIRMED'
            """)

        code, output, error = self.lookup_candidates(
            vid, source
        )

        self.assertEqual(code, 0)
        self.assertEqual(error, "")
        self.assertEqual(
            json.loads(output)["candidate_count"],
            0,
        )

    def test_candidates_unknown_application(self):
        source = self.create_acquisition_source()

        code, output, error = self.lookup_candidates(
            999999, source
        )

        self.assertEqual(code, 1)
        self.assertEqual(output, "")
        self.assertIn("application not found", error)

    def test_candidates_draft_application(self):
        vid = self.create_application(submit=False)
        source = self.create_acquisition_source()

        code, output, error = self.lookup_candidates(
            vid, source
        )

        self.assertEqual(code, 1)
        self.assertEqual(output, "")
        self.assertIn("must be pending review", error)

    def test_missing_acquisition_database(self):
        vid = self.create_application()
        source = self.root / "missing-registry.db"

        code, output, error = self.lookup_candidates(
            vid, source
        )

        self.assertEqual(code, 1)
        self.assertEqual(output, "")
        self.assertTrue(error.startswith("Error:"))
        self.assertFalse(source.exists())

    def test_candidates_preserve_both_databases(self):
        vid = self.create_application()
        source = self.create_acquisition_source()

        registration_before = self.path.read_bytes()
        acquisition_before = source.read_bytes()

        code, output, error = self.lookup_candidates(
            vid, source
        )

        self.assertEqual(code, 0)
        self.assertEqual(error, "")

        self.assertEqual(
            self.path.read_bytes(),
            registration_before,
        )

        self.assertEqual(
            source.read_bytes(),
            acquisition_before,
        )


    def test_extract_directory(self):
        url = "https://court.example.invalid/providers.pdf"
        host = "court.example.invalid"

        expected = {
            "status": "extracted_unverified",
            "requested_url": url,
            "source_url": url,
            "content_type": "application/pdf",
            "content_sha256": "a" * 64,
            "extraction_method": "docling",
            "record_count": 1,
            "records": [
                {
                    "name": "Example Provider",
                    "phone": "9255550100",
                },
            ],
        }

        with patch(
            "backend.verification.admin.extract_directory",
            return_value=expected,
        ) as extract:
            code, output, error = self.run_cli(
                "extract",
                url,
                "--authorized-host",
                host,
            )

        self.assertEqual(code, 0)
        self.assertEqual(error, "")
        self.assertEqual(json.loads(output), expected)

        extract.assert_called_once_with(url, host)

    def test_extract_without_registration_database(self):
        missing = self.root / "missing.db"

        with patch(
            "backend.verification.admin.extract_directory",
            return_value={
                "status": "extracted_unverified",
                "record_count": 0,
                "records": [],
            },
        ):
            code, output, error = self.run_cli(
                "extract",
                "https://court.example.invalid/providers.pdf",
                "--authorized-host",
                "court.example.invalid",
                database=missing,
            )

        self.assertEqual(code, 0)
        self.assertEqual(error, "")
        self.assertFalse(missing.exists())

    def test_extract_requires_authorized_host(self):
        with patch(
            "backend.verification.admin.extract_directory"
        ) as extract:
            with self.assertRaises(SystemExit) as result:
                self.run_cli(
                    "extract",
                    "https://court.example.invalid/providers.pdf",
                )

        self.assertEqual(result.exception.code, 2)
        extract.assert_not_called()

    def test_extract_failure(self):
        with patch(
            "backend.verification.admin.extract_directory",
            side_effect=ValueError(
                "Directory extraction failed."
            ),
        ):
            code, output, error = self.run_cli(
                "extract",
                "https://court.example.invalid/providers.pdf",
                "--authorized-host",
                "court.example.invalid",
            )

        self.assertEqual(code, 1)
        self.assertEqual(output, "")
        self.assertIn(
            "Directory extraction failed",
            error,
        )

    def test_extract_preserves_registration_database(self):
        self.create_application()

        before = self.path.read_bytes()

        with patch(
            "backend.verification.admin.extract_directory",
            return_value={
                "status": "extracted_unverified",
                "record_count": 0,
                "records": [],
            },
        ):
            code, output, error = self.run_cli(
                "extract",
                "https://court.example.invalid/providers.pdf",
                "--authorized-host",
                "court.example.invalid",
            )

        self.assertEqual(code, 0)
        self.assertEqual(error, "")
        self.assertEqual(self.path.read_bytes(), before)


    def create_credential(self):
        self.storage = self.root / "credentials"
        self.exports = self.root / "review-exports"

        save_application(
            EMAIL,
            "no",
            "CA",
            database_path=self.path,
        )

        output = BytesIO()

        Image.new("RGB", (20, 20), "white").save(
            output,
            format="PNG",
        )

        self.original = output.getvalue()

        save_document(
            EMAIL,
            "professional_training",
            self.original,
            database_path=self.path,
            storage_path=self.storage,
        )

        with closing(connect(self.path)) as db:
            document = dict(db.execute("""
                SELECT *
                FROM verification_documents
            """).fetchone())

        self.vid = document["verification_id"]
        self.did = document["document_id"]
        self.source_file = (
            self.storage / document["storage_key"]
        )

    def export_credential(self, vid=None, did=None):
        with patch(
            "backend.verification.document_export.DEFAULT_EXPORT_PATH",
            self.exports,
        ), patch.dict(
            "os.environ",
            {
                "VERIFICATION_STORAGE_PATH": str(self.storage),
            },
        ):
            return self.run_cli(
                "document",
                str(self.vid if vid is None else vid),
                str(self.did if did is None else did),
            )

    def test_document_export(self):
        self.create_credential()

        code, output, error = self.export_credential()

        self.assertEqual(code, 0)
        self.assertEqual(error, "")

        result = json.loads(output)
        exported = Path(result["export_path"])

        self.assertEqual(exported.parent, self.exports)
        self.assertEqual(exported.read_bytes(), self.original)
        self.assertEqual(exported.suffix, ".png")

        self.assertEqual(
            result["sha256"],
            hashlib.sha256(self.original).hexdigest(),
        )

    def test_document_export_permissions(self):
        self.create_credential()

        code, output, error = self.export_credential()

        self.assertEqual(code, 0)
        self.assertEqual(error, "")

        exported = Path(json.loads(output)["export_path"])

        self.assertEqual(
            stat.S_IMODE(exported.stat().st_mode),
            0o600,
        )

        self.assertEqual(
            stat.S_IMODE(exported.parent.stat().st_mode),
            0o700,
        )

    def test_document_export_metadata_only(self):
        self.create_credential()

        code, output, error = self.export_credential()

        self.assertEqual(code, 0)
        self.assertEqual(error, "")

        result = json.loads(output)

        self.assertNotIn("data", result)
        self.assertNotIn("storage_key", result)
        self.assertEqual(result["verification_id"], self.vid)
        self.assertEqual(result["document_id"], self.did)
        self.assertEqual(result["status"], "pending")

    def test_document_export_wrong_application(self):
        self.create_credential()

        code, output, error = self.export_credential(
            vid=-1
        )

        self.assertEqual(code, 1)
        self.assertEqual(output, "")
        self.assertIn("not found", error)
        self.assertFalse(self.exports.exists())

    def test_document_export_unknown_document(self):
        self.create_credential()

        code, output, error = self.export_credential(
            did=-1
        )

        self.assertEqual(code, 1)
        self.assertEqual(output, "")
        self.assertIn("not found", error)
        self.assertFalse(self.exports.exists())

    def test_document_export_tampered_source(self):
        self.create_credential()

        modified = bytearray(self.original)
        modified[-1] ^= 1

        self.source_file.write_bytes(modified)

        code, output, error = self.export_credential()

        self.assertEqual(code, 1)
        self.assertEqual(output, "")
        self.assertIn("integrity", error)
        self.assertFalse(self.exports.exists())

    def test_document_export_preserves_database(self):
        self.create_credential()

        before = self.path.read_bytes()

        code, output, error = self.export_credential()

        self.assertEqual(code, 0)
        self.assertEqual(error, "")
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(
            self.source_file.read_bytes(),
            self.original,
        )


    def prepare_document_review(self):
        self.create_credential()

        save_profile(
            EMAIL,
            {
                "first_name": "Example",
                "last_name": "Provider",
                "provider_type": "individual",
                "state_code": "CA",
            },
            database_path=self.path,
        )

        with closing(connect(self.path)) as db, db:
            db.execute("""
                UPDATE provider_verifications
                SET status = 'pending',
                    submission_revision = 1
                WHERE verification_id = ?
            """, (self.vid,))

        self.sha256 = hashlib.sha256(
            self.original
        ).hexdigest()

    def review_credential(
        self,
        revision=1,
        sha256=None,
        decision="accepted",
        reviewer="administrator",
        notes=None,
    ):
        arguments = [
            "review-document",
            str(self.vid),
            str(self.did),
            "--revision",
            str(revision),
            "--sha256",
            self.sha256 if sha256 is None else sha256,
            "--decision",
            decision,
            "--reviewed-by",
            reviewer,
        ]

        if notes is not None:
            arguments.extend(["--notes", notes])

        return self.run_cli(*arguments)

    def document_review_snapshot(self):
        with closing(connect(self.path)) as db:
            return {
                table: [
                    dict(row)
                    for row in db.execute(
                        f"SELECT * FROM {table} ORDER BY rowid"
                    )
                ]
                for table in (
                    "provider_verifications",
                    "verification_documents",
                    "verification_review_events",
                    "registrations",
                )
            }

    def test_review_document_acceptance(self):
        self.prepare_document_review()

        code, output, error = self.review_credential(
            notes="Training certificate confirmed."
        )

        self.assertEqual(code, 0)
        self.assertEqual(error, "")

        result = json.loads(output)
        snapshot = self.document_review_snapshot()

        self.assertEqual(result["status"], "accepted")
        self.assertEqual(result["sha256"], self.sha256)
        self.assertEqual(
            result["reviewed_by"],
            "administrator",
        )

        document = snapshot["verification_documents"][0]
        events = snapshot["verification_review_events"]

        self.assertEqual(document["status"], "accepted")
        self.assertEqual(len(events), 1)
        self.assertEqual(
            events[0]["event_id"],
            result["event_id"],
        )
        self.assertEqual(
            events[0]["action"],
            "document_accepted",
        )
        self.assertEqual(
            events[0]["document_sha256"],
            self.sha256,
        )

    def test_review_document_rejection(self):
        self.prepare_document_review()

        code, output, error = self.review_credential(
            decision="rejected",
            notes="Certificate has expired.",
        )

        self.assertEqual(code, 0)
        self.assertEqual(error, "")

        result = json.loads(output)

        self.assertEqual(result["status"], "rejected")
        self.assertEqual(
            result["review_notes"],
            "Certificate has expired.",
        )

        events = self.document_review_snapshot()[
            "verification_review_events"
        ]

        self.assertEqual(len(events), 1)
        self.assertEqual(
            events[0]["action"],
            "document_rejected",
        )

    def assert_review_failure(self, expected_error, **arguments):
        before = self.document_review_snapshot()
        source_before = self.source_file.read_bytes()

        code, output, error = self.review_credential(
            **arguments
        )

        self.assertEqual(code, 1)
        self.assertEqual(output, "")
        self.assertIn(expected_error, error)

        self.assertEqual(
            self.document_review_snapshot(),
            before,
        )

        self.assertEqual(
            self.source_file.read_bytes(),
            source_before,
        )

    def test_review_document_rejection_requires_reason(self):
        self.prepare_document_review()

        self.assert_review_failure(
            "A reason is required",
            decision="rejected",
        )

    def test_review_document_stale_revision(self):
        self.prepare_document_review()

        with closing(connect(self.path)) as db, db:
            db.execute("""
                UPDATE provider_verifications
                SET submission_revision = 2
                WHERE verification_id = ?
            """, (self.vid,))

        self.assert_review_failure(
            "submission revision has changed",
            revision=1,
        )

        code, output, error = self.review_credential(
            revision=2,
        )

        self.assertEqual(code, 0)
        self.assertEqual(error, "")
        self.assertEqual(
            json.loads(output)["status"],
            "accepted",
        )

    def test_review_document_wrong_fingerprint(self):
        self.prepare_document_review()

        self.assert_review_failure(
            "credential has changed",
            sha256="0" * 64,
        )

    def test_review_document_invalid_fingerprint(self):
        self.prepare_document_review()

        self.assert_review_failure(
            "Valid reviewed document SHA-256 is required",
            sha256="invalid",
        )

    def test_review_document_empty_reviewer(self):
        self.prepare_document_review()

        self.assert_review_failure(
            "Reviewer identification is required",
            reviewer="   ",
        )

    def test_review_document_duplicate_decision(self):
        self.prepare_document_review()

        code, output, error = self.review_credential()

        self.assertEqual(code, 0)

        self.assert_review_failure(
            "Document status has not changed"
        )

    def test_review_document_preserves_audit_history(self):
        self.prepare_document_review()

        decisions = (
            ("accepted", "Initial review confirmed."),
            ("rejected", "Additional issue identified."),
            ("accepted", "Issue independently resolved."),
        )

        for decision, notes in decisions:
            code, output, error = self.review_credential(
                decision=decision,
                notes=notes,
            )

            self.assertEqual(code, 0)
            self.assertEqual(error, "")

        events = self.document_review_snapshot()[
            "verification_review_events"
        ]

        self.assertEqual(
            [event["new_status"] for event in events],
            ["accepted", "rejected", "accepted"],
        )

    def test_review_document_does_not_publish_or_approve(self):
        self.prepare_document_review()

        code, output, error = self.review_credential()

        self.assertEqual(code, 0)

        snapshot = self.document_review_snapshot()

        self.assertEqual(
            snapshot["provider_verifications"][0]["status"],
            "pending",
        )

        self.assertEqual(
            snapshot["registrations"][0]["status"],
            "hidden",
        )

    def test_review_document_required_arguments(self):
        self.prepare_document_review()

        options = {
            "--revision": "1",
            "--sha256": self.sha256,
            "--decision": "accepted",
            "--reviewed-by": "administrator",
        }

        before = self.document_review_snapshot()

        for missing in options:
            with self.subTest(missing=missing):
                arguments = [
                    "review-document",
                    str(self.vid),
                    str(self.did),
                ]

                for key, value in options.items():
                    if key != missing:
                        arguments.extend([key, value])

                with self.assertRaises(SystemExit) as result:
                    self.run_cli(*arguments)

                self.assertEqual(result.exception.code, 2)

        self.assertEqual(
            self.document_review_snapshot(),
            before,
        )


    def prepare_identity_review(self):
        self.identity_vid = self.create_application()

    def record_identity(
        self,
        revision=1,
        status="verified",
        first_name="Example",
        middle_name=None,
        last_name="Provider",
        reviewer="administrator",
        notes="Live video identity review completed.",
    ):
        arguments = [
            "identity",
            str(self.identity_vid),
            "--revision",
            str(revision),
            "--status",
            status,
            "--reviewed-by",
            reviewer,
            "--notes",
            notes,
        ]

        for option, value in (
            ("--first-name", first_name),
            ("--middle-name", middle_name),
            ("--last-name", last_name),
        ):
            if value is not None:
                arguments.extend([option, value])

        return self.run_cli(*arguments)

    def identity_snapshot(self):
        with closing(connect(self.path)) as db:
            return {
                table: [
                    dict(row)
                    for row in db.execute(
                        f"SELECT * FROM {table} ORDER BY rowid"
                    )
                ]
                for table in (
                    "provider_verifications",
                    "verification_identity_checks",
                    "registrations",
                )
            }

    def assert_identity_failure(
        self,
        expected_error,
        **arguments,
    ):
        before = self.identity_snapshot()

        code, output, error = self.record_identity(
            **arguments
        )

        self.assertEqual(code, 1)
        self.assertEqual(output, "")
        self.assertIn(expected_error, error)
        self.assertEqual(
            self.identity_snapshot(),
            before,
        )

    def test_identity_verified(self):
        self.prepare_identity_review()

        code, output, error = self.record_identity()

        self.assertEqual(code, 0)
        self.assertEqual(error, "")

        result = json.loads(output)

        self.assertEqual(result["status"], "verified")
        self.assertEqual(result["method"], "manual_video")
        self.assertEqual(result["submission_revision"], 1)
        self.assertEqual(
            result["verified_first_name"],
            "Example",
        )
        self.assertEqual(
            result["verified_last_name"],
            "Provider",
        )
        self.assertEqual(
            result["reviewed_by"],
            "administrator",
        )

        history = self.identity_snapshot()[
            "verification_identity_checks"
        ]

        self.assertEqual(history, [result])

    def test_identity_failed(self):
        self.prepare_identity_review()

        code, output, error = self.record_identity(
            status="failed",
            notes="Identity could not be confirmed.",
        )

        self.assertEqual(code, 0)
        self.assertEqual(error, "")

        result = json.loads(output)

        self.assertEqual(result["status"], "failed")
        self.assertIsNone(result["verified_first_name"])
        self.assertIsNone(result["verified_middle_name"])
        self.assertIsNone(result["verified_last_name"])

    def test_identity_inconclusive(self):
        self.prepare_identity_review()

        code, output, error = self.record_identity(
            status="inconclusive",
            first_name=None,
            last_name=None,
            notes="Additional identity review required.",
        )

        self.assertEqual(code, 0)
        self.assertEqual(error, "")

        result = json.loads(output)

        self.assertEqual(
            result["status"],
            "inconclusive",
        )
        self.assertIsNone(result["verified_first_name"])
        self.assertIsNone(result["verified_last_name"])

    def test_identity_missing_verified_names(self):
        self.prepare_identity_review()

        for field in ("first_name", "last_name"):
            with self.subTest(field=field):
                self.assert_identity_failure(
                    "first and last names are required",
                    **{field: None},
                )

    def test_identity_mismatched_name(self):
        self.prepare_identity_review()

        self.assert_identity_failure(
            "does not match provider identity",
            last_name="Different",
        )

    def test_identity_middle_name(self):
        self.prepare_identity_review()

        with closing(connect(self.path)) as db, db:
            db.execute("""
                UPDATE registrations
                SET middle_name = 'Middle'
                WHERE account_email = ?
            """, (EMAIL,))

        self.assert_identity_failure(
            "does not match provider identity",
        )

        code, output, error = self.record_identity(
            middle_name="Middle",
        )

        self.assertEqual(code, 0)
        self.assertEqual(error, "")
        self.assertEqual(
            json.loads(output)["verified_middle_name"],
            "Middle",
        )

    def test_identity_stale_revision(self):
        self.prepare_identity_review()

        with closing(connect(self.path)) as db, db:
            db.execute("""
                UPDATE provider_verifications
                SET submission_revision = 2
                WHERE verification_id = ?
            """, (self.identity_vid,))

        self.assert_identity_failure(
            "submission revision has changed",
            revision=1,
        )

        code, output, error = self.record_identity(
            revision=2,
        )

        self.assertEqual(code, 0)
        self.assertEqual(error, "")
        self.assertEqual(
            json.loads(output)["submission_revision"],
            2,
        )

    def test_identity_empty_reviewer(self):
        self.prepare_identity_review()

        self.assert_identity_failure(
            "Reviewer is required",
            reviewer="   ",
        )

    def test_identity_empty_notes(self):
        self.prepare_identity_review()

        self.assert_identity_failure(
            "Review notes are required",
            notes="   ",
        )

    def test_identity_preserves_history(self):
        self.prepare_identity_review()

        for status in (
            "inconclusive",
            "verified",
            "failed",
            "verified",
        ):
            code, output, error = self.record_identity(
                status=status,
            )

            self.assertEqual(code, 0)
            self.assertEqual(error, "")

        history = self.identity_snapshot()[
            "verification_identity_checks"
        ]

        self.assertEqual(
            [row["status"] for row in history],
            [
                "inconclusive",
                "verified",
                "failed",
                "verified",
            ],
        )

    def test_identity_does_not_publish_or_approve(self):
        self.prepare_identity_review()

        before = self.identity_snapshot()

        code, output, error = self.record_identity()

        self.assertEqual(code, 0)
        self.assertEqual(error, "")

        after = self.identity_snapshot()

        self.assertEqual(
            after["provider_verifications"],
            before["provider_verifications"],
        )

        self.assertEqual(
            after["registrations"],
            before["registrations"],
        )

        self.assertEqual(
            after["provider_verifications"][0]["status"],
            "pending",
        )

        self.assertEqual(
            after["registrations"][0]["status"],
            "hidden",
        )

    def test_identity_required_arguments(self):
        self.prepare_identity_review()

        options = {
            "--revision": "1",
            "--status": "verified",
            "--reviewed-by": "administrator",
            "--notes": "Identity review completed.",
        }

        before = self.identity_snapshot()

        for missing in options:
            with self.subTest(missing=missing):
                arguments = [
                    "identity",
                    str(self.identity_vid),
                    "--first-name",
                    "Example",
                    "--last-name",
                    "Provider",
                ]

                for key, value in options.items():
                    if key != missing:
                        arguments.extend([key, value])

                with self.assertRaises(SystemExit) as result:
                    self.run_cli(*arguments)

                self.assertEqual(result.exception.code, 2)

        self.assertEqual(
            self.identity_snapshot(),
            before,
        )


    def prepare_court_review(self):
        self.court_vid = self.create_application()

    def record_court(self, **overrides):
        options = {
            "--revision": "1",
            "--court-name": "Example Superior Court",
            "--state": "CA",
            "--county": "Contra Costa",
            "--source-url": (
                "https://court.example.invalid/providers.pdf"
            ),
            "--authorized-host": "court.example.invalid",
            "--listed-name": "Example Provider",
            "--listed-phone": "9255550100",
            "--listed-email": EMAIL,
            "--extraction-method": "docling",
            "--sha256": "a" * 64,
            "--reviewed-by": "administrator",
            "--notes": "Official court listing reviewed.",
        }

        for key, value in overrides.items():
            option = "--" + key.replace("_", "-")
            options[option] = value

        arguments = [
            "court-evidence",
            str(self.court_vid),
        ]

        for key, value in options.items():
            if value is not None:
                arguments.extend([key, str(value)])

        return self.run_cli(*arguments)

    def court_snapshot(self):
        with closing(connect(self.path)) as db:
            return {
                table: [
                    dict(row)
                    for row in db.execute(
                        f"SELECT * FROM {table} ORDER BY rowid"
                    )
                ]
                for table in (
                    "provider_verifications",
                    "verification_court_evidence",
                    "registrations",
                )
            }

    def assert_court_failure(
        self,
        expected_error,
        **arguments,
    ):
        before = self.court_snapshot()

        code, output, error = self.record_court(
            **arguments
        )

        self.assertEqual(code, 1)
        self.assertEqual(output, "")
        self.assertIn(expected_error, error)
        self.assertEqual(
            self.court_snapshot(),
            before,
        )

    def test_court_evidence_docling(self):
        self.prepare_court_review()

        code, output, error = self.record_court()

        self.assertEqual(code, 0)
        self.assertEqual(error, "")

        result = json.loads(output)

        self.assertEqual(
            result["verification_id"],
            self.court_vid,
        )
        self.assertEqual(result["submission_revision"], 1)
        self.assertEqual(result["extraction_method"], "docling")
        self.assertEqual(result["content_sha256"], "a" * 64)
        self.assertEqual(result["state_code"], "CA")
        self.assertEqual(result["county"], "Contra Costa")
        self.assertTrue(result["matching_evidence"])

        history = self.court_snapshot()[
            "verification_court_evidence"
        ]

        self.assertEqual(len(history), 1)

        self.assertEqual(
            history[0]["evidence_id"],
            result["evidence_id"],
        )

    def test_court_evidence_html(self):
        self.prepare_court_review()

        code, output, error = self.record_court(
            extraction_method="html",
            source_url=(
                "https://court.example.invalid/providers"
            ),
        )

        self.assertEqual(code, 0)
        self.assertEqual(error, "")
        self.assertEqual(
            json.loads(output)["extraction_method"],
            "html",
        )

    def test_court_evidence_manual_confirmation(self):
        self.prepare_court_review()

        code, output, error = self.record_court(
            extraction_method="manual",
            source_url=(
                "https://court.example.invalid/providers"
            ),
            sha256=None,
        )

        self.assertEqual(code, 0)
        self.assertEqual(error, "")

        result = json.loads(output)

        self.assertEqual(
            result["extraction_method"],
            "manual",
        )
        self.assertIsNone(result["content_sha256"])

    def test_court_evidence_email_match(self):
        self.prepare_court_review()

        code, output, error = self.record_court(
            listed_phone=None,
        )

        self.assertEqual(code, 0)
        self.assertEqual(error, "")

        self.assertIn(
            "verified_account_email",
            json.loads(output)["matching_evidence"],
        )

    def test_court_evidence_phone_match(self):
        self.prepare_court_review()

        code, output, error = self.record_court(
            listed_email=None,
        )

        self.assertEqual(code, 0)
        self.assertEqual(error, "")

        self.assertIn(
            "unverified_phone",
            json.loads(output)["matching_evidence"],
        )

    def test_court_evidence_missing_contact(self):
        self.prepare_court_review()

        self.assert_court_failure(
            "Listed phone or email is required",
            listed_phone=None,
            listed_email=None,
        )

    def test_court_evidence_mismatched_name(self):
        self.prepare_court_review()

        self.assert_court_failure(
            "does not match provider identity",
            listed_name="Different Provider",
        )

    def test_court_evidence_mismatched_contact(self):
        self.prepare_court_review()

        self.assert_court_failure(
            "does not match provider identity",
            listed_phone="4155550100",
            listed_email="different@example.invalid",
        )

    def test_court_evidence_unauthorized_source(self):
        self.prepare_court_review()

        for url in (
            "http://court.example.invalid/providers.pdf",
            "https://external.example.invalid/providers.pdf",
            "https://court.example.invalid:8080/providers.pdf",
        ):
            with self.subTest(url=url):
                self.assert_court_failure(
                    "authorized HTTPS hostname",
                    source_url=url,
                )

    def test_court_evidence_missing_fingerprint(self):
        self.prepare_court_review()

        for method in ("docling", "html"):
            with self.subTest(method=method):
                self.assert_court_failure(
                    "Document fingerprint is required",
                    extraction_method=method,
                    sha256=None,
                )

    def test_court_evidence_invalid_fingerprint(self):
        self.prepare_court_review()

        self.assert_court_failure(
            "Invalid document fingerprint",
            sha256="invalid",
        )

    def test_court_evidence_wrong_jurisdiction(self):
        self.prepare_court_review()

        self.assert_court_failure(
            "Court jurisdiction does not match application",
            state="NV",
        )

    def test_court_evidence_stale_revision(self):
        self.prepare_court_review()

        with closing(connect(self.path)) as db, db:
            db.execute("""
                UPDATE provider_verifications
                SET submission_revision = 2
                WHERE verification_id = ?
            """, (self.court_vid,))

        self.assert_court_failure(
            "submission revision has changed",
            revision=1,
        )

        code, output, error = self.record_court(
            revision=2,
        )

        self.assertEqual(code, 0)
        self.assertEqual(error, "")
        self.assertEqual(
            json.loads(output)["submission_revision"],
            2,
        )

    def test_court_evidence_preserves_history(self):
        self.prepare_court_review()

        for digest in ("a" * 64, "b" * 64):
            code, output, error = self.record_court(
                sha256=digest,
            )

            self.assertEqual(code, 0)
            self.assertEqual(error, "")

        history = self.court_snapshot()[
            "verification_court_evidence"
        ]

        self.assertEqual(
            [row["content_sha256"] for row in history],
            ["a" * 64, "b" * 64],
        )

        self.assert_court_failure(
            "does not match provider identity",
            listed_name="Different Provider",
        )

    def test_court_evidence_does_not_publish_or_approve(self):
        self.prepare_court_review()

        before = self.court_snapshot()

        code, output, error = self.record_court()

        self.assertEqual(code, 0)
        self.assertEqual(error, "")

        after = self.court_snapshot()

        self.assertEqual(
            after["provider_verifications"],
            before["provider_verifications"],
        )

        self.assertEqual(
            after["registrations"],
            before["registrations"],
        )

        self.assertEqual(
            after["provider_verifications"][0]["status"],
            "pending",
        )

        self.assertEqual(
            after["registrations"][0]["status"],
            "hidden",
        )

    def test_court_evidence_required_arguments(self):
        self.prepare_court_review()

        before = self.court_snapshot()

        for field in (
            "revision",
            "court_name",
            "state",
            "source_url",
            "authorized_host",
            "listed_name",
            "extraction_method",
            "reviewed_by",
            "notes",
        ):
            with self.subTest(field=field):
                with self.assertRaises(SystemExit) as result:
                    self.record_court(**{field: None})

                self.assertEqual(result.exception.code, 2)

        self.assertEqual(
            self.court_snapshot(),
            before,
        )


    def prepare_qualification_review(self):
        self.qualification_vid = self.create_application()

    def record_qualification(self, **overrides):
        options = {
            "--revision": "1",
            "--type": "professional_training",
            "--status": "confirmed",
            "--evidence-reference": "Training certificate reviewed.",
            "--valid-until": None,
            "--reviewed-by": "administrator",
            "--notes": "Qualification independently confirmed.",
        }

        for key, value in overrides.items():
            option = "--" + key.replace("_", "-")
            options[option] = value

        arguments = [
            "qualification",
            str(self.qualification_vid),
        ]

        for key, value in options.items():
            if value is not None:
                arguments.extend([key, str(value)])

        return self.run_cli(*arguments)

    def qualification_snapshot(self):
        with closing(connect(self.path)) as db:
            return {
                table: [
                    dict(row)
                    for row in db.execute(
                        f"SELECT * FROM {table} ORDER BY rowid"
                    )
                ]
                for table in (
                    "provider_verifications",
                    "verification_qualification_checks",
                    "registrations",
                )
            }

    def assert_qualification_failure(
        self,
        expected_error,
        **arguments,
    ):
        before = self.qualification_snapshot()

        code, output, error = self.record_qualification(
            **arguments
        )

        self.assertEqual(code, 1)
        self.assertEqual(output, "")
        self.assertIn(expected_error, error)

        self.assertEqual(
            self.qualification_snapshot(),
            before,
        )

    def test_qualification_confirmed(self):
        self.prepare_qualification_review()

        code, output, error = self.record_qualification()

        self.assertEqual(code, 0)
        self.assertEqual(error, "")

        result = json.loads(output)

        self.assertEqual(result["status"], "confirmed")
        self.assertEqual(
            result["qualification_type"],
            "professional_training",
        )
        self.assertEqual(result["submission_revision"], 1)
        self.assertEqual(
            result["reviewed_by"],
            "administrator",
        )
        self.assertEqual(
            result["evidence_reference"],
            "Training certificate reviewed.",
        )

        self.assertEqual(
            self.qualification_snapshot()[
                "verification_qualification_checks"
            ],
            [result],
        )

    def test_qualification_failed(self):
        self.prepare_qualification_review()

        code, output, error = self.record_qualification(
            status="failed",
            evidence_reference=None,
            notes="Qualification could not be confirmed.",
        )

        self.assertEqual(code, 0)
        self.assertEqual(error, "")
        self.assertEqual(
            json.loads(output)["status"],
            "failed",
        )

    def test_qualification_inconclusive(self):
        self.prepare_qualification_review()

        code, output, error = self.record_qualification(
            status="inconclusive",
            evidence_reference=None,
            notes="Additional evidence required.",
        )

        self.assertEqual(code, 0)
        self.assertEqual(error, "")
        self.assertEqual(
            json.loads(output)["status"],
            "inconclusive",
        )

    def test_qualification_not_applicable(self):
        self.prepare_qualification_review()

        code, output, error = self.record_qualification(
            status="not_applicable",
            evidence_reference="Documented exception.",
            notes="Exception independently reviewed.",
        )

        self.assertEqual(code, 0)
        self.assertEqual(error, "")
        self.assertEqual(
            json.loads(output)["status"],
            "not_applicable",
        )

    def test_qualification_required_evidence(self):
        self.prepare_qualification_review()

        for status in ("confirmed", "not_applicable"):
            for evidence in (None, "   "):
                with self.subTest(
                    status=status,
                    evidence=evidence,
                ):
                    self.assert_qualification_failure(
                        "Evidence reference is required",
                        status=status,
                        evidence_reference=evidence,
                    )

    def test_qualification_valid_expiration(self):
        self.prepare_qualification_review()

        code, output, error = self.record_qualification(
            valid_until="2099-12-31",
        )

        self.assertEqual(code, 0)
        self.assertEqual(error, "")
        self.assertEqual(
            json.loads(output)["valid_until"],
            "2099-12-31",
        )

    def test_qualification_expired(self):
        self.prepare_qualification_review()

        self.assert_qualification_failure(
            "expiration date has passed",
            valid_until="2000-01-01",
        )

    def test_qualification_invalid_expiration(self):
        self.prepare_qualification_review()

        for value in ("invalid", "2099-02-30"):
            with self.subTest(value=value):
                self.assert_qualification_failure(
                    "Invalid qualification expiration date",
                    valid_until=value,
                )

    def test_qualification_unconfirmed_expiration(self):
        self.prepare_qualification_review()

        for status in (
            "failed",
            "inconclusive",
            "not_applicable",
        ):
            with self.subTest(status=status):
                self.assert_qualification_failure(
                    "Only confirmed qualifications",
                    status=status,
                    valid_until="2099-12-31",
                )

    def test_qualification_stale_revision(self):
        self.prepare_qualification_review()

        with closing(connect(self.path)) as db, db:
            db.execute("""
                UPDATE provider_verifications
                SET submission_revision = 2
                WHERE verification_id = ?
            """, (self.qualification_vid,))

        self.assert_qualification_failure(
            "submission revision has changed",
            revision=1,
        )

        code, output, error = self.record_qualification(
            revision=2,
        )

        self.assertEqual(code, 0)
        self.assertEqual(error, "")
        self.assertEqual(
            json.loads(output)["submission_revision"],
            2,
        )

    def test_qualification_agency_authorization(self):
        self.prepare_qualification_review()

        self.assert_qualification_failure(
            "Agency authorization requires an agency profile",
            type="agency_authorization",
        )

        with closing(connect(self.path)) as db, db:
            db.execute("""
                UPDATE registrations
                SET provider_type = 'agency',
                    business_name = 'Example Agency'
                WHERE account_email = ?
            """, (EMAIL,))

        code, output, error = self.record_qualification(
            type="agency_authorization",
        )

        self.assertEqual(code, 0)
        self.assertEqual(error, "")
        self.assertEqual(
            json.loads(output)["qualification_type"],
            "agency_authorization",
        )

    def test_qualification_all_types(self):
        from backend.verification.qualifications import (
            QUALIFICATION_TYPES,
        )

        self.prepare_qualification_review()

        with closing(connect(self.path)) as db, db:
            db.execute("""
                UPDATE registrations
                SET provider_type = 'agency',
                    business_name = 'Example Agency'
                WHERE account_email = ?
            """, (EMAIL,))

        for kind in sorted(QUALIFICATION_TYPES):
            with self.subTest(kind=kind):
                code, output, error = (
                    self.record_qualification(type=kind)
                )

                self.assertEqual(code, 0)
                self.assertEqual(error, "")
                self.assertEqual(
                    json.loads(output)["qualification_type"],
                    kind,
                )

        history = self.qualification_snapshot()[
            "verification_qualification_checks"
        ]

        self.assertEqual(
            {row["qualification_type"] for row in history},
            QUALIFICATION_TYPES,
        )

    def test_qualification_preserves_history(self):
        self.prepare_qualification_review()

        expected = []

        for kind, status in (
            ("professional_training", "confirmed"),
            ("trustline_registration", "confirmed"),
            ("trustline_registration", "failed"),
            ("trustline_registration", "confirmed"),
        ):
            code, output, error = self.record_qualification(
                type=kind,
                status=status,
            )

            self.assertEqual(code, 0)
            self.assertEqual(error, "")
            expected.append(json.loads(output))

        self.assertEqual(
            self.qualification_snapshot()[
                "verification_qualification_checks"
            ],
            expected,
        )

        self.assert_qualification_failure(
            "Evidence reference is required",
            evidence_reference=None,
        )

    def test_qualification_empty_reviewer_or_notes(self):
        self.prepare_qualification_review()

        self.assert_qualification_failure(
            "Reviewer is required",
            reviewed_by="   ",
        )

        self.assert_qualification_failure(
            "Review notes are required",
            notes="   ",
        )

    def test_qualification_does_not_publish_or_approve(self):
        self.prepare_qualification_review()

        before = self.qualification_snapshot()

        code, output, error = self.record_qualification()

        self.assertEqual(code, 0)
        self.assertEqual(error, "")

        after = self.qualification_snapshot()

        self.assertEqual(
            after["provider_verifications"],
            before["provider_verifications"],
        )

        self.assertEqual(
            after["registrations"],
            before["registrations"],
        )

        self.assertEqual(
            after["provider_verifications"][0]["status"],
            "pending",
        )

        self.assertEqual(
            after["registrations"][0]["status"],
            "hidden",
        )

    def test_qualification_required_arguments(self):
        self.prepare_qualification_review()

        before = self.qualification_snapshot()

        for field in (
            "revision",
            "type",
            "status",
            "reviewed_by",
            "notes",
        ):
            with self.subTest(field=field):
                with self.assertRaises(SystemExit) as result:
                    self.record_qualification(
                        **{field: None}
                    )

                self.assertEqual(result.exception.code, 2)

        self.assertEqual(
            self.qualification_snapshot(),
            before,
        )

    def test_qualification_invalid_cli_choices(self):
        self.prepare_qualification_review()

        before = self.qualification_snapshot()

        for field in ("type", "status"):
            with self.subTest(field=field):
                with self.assertRaises(SystemExit) as result:
                    self.record_qualification(
                        **{field: "unsupported"}
                    )

                self.assertEqual(result.exception.code, 2)

        self.assertEqual(
            self.qualification_snapshot(),
            before,
        )


    def prepare_application_decision(self):
        self.decision_vid = self.create_application()

    def record_application_decision(
        self,
        command="request-information",
        **overrides,
    ):
        options = {
            "--revision": "1",
            "--reviewed-by": "administrator",
            "--notes": "Additional professional evidence required.",
        }

        for key, value in overrides.items():
            option = "--" + key.replace("_", "-")
            options[option] = value

        arguments = [
            command,
            str(self.decision_vid),
        ]

        for key, value in options.items():
            if value is not None:
                arguments.extend([key, str(value)])

        return self.run_cli(*arguments)

    def application_decision_snapshot(self):
        with closing(connect(self.path)) as db:
            return {
                table: [
                    dict(row)
                    for row in db.execute(
                        f"SELECT * FROM {table} ORDER BY rowid"
                    )
                ]
                for table in (
                    "provider_verifications",
                    "verification_review_events",
                    "verification_approvals",
                    "registrations",
                )
            }

    def assert_application_decision_failure(
        self,
        expected_error,
        **arguments,
    ):
        before = self.application_decision_snapshot()

        code, output, error = (
            self.record_application_decision(**arguments)
        )

        self.assertEqual(code, 1)
        self.assertEqual(output, "")
        self.assertIn(expected_error, error)

        self.assertEqual(
            self.application_decision_snapshot(),
            before,
        )

    def test_application_request_information(self):
        self.prepare_application_decision()

        code, output, error = (
            self.record_application_decision()
        )

        self.assertEqual(code, 0)
        self.assertEqual(error, "")

        result = json.loads(output)

        self.assertEqual(
            result["status"],
            "additional_information_required",
        )

        snapshot = self.application_decision_snapshot()
        event = snapshot["verification_review_events"][0]

        self.assertEqual(
            event["event_id"],
            result["event_id"],
        )
        self.assertEqual(
            event["action"],
            "additional_information_requested",
        )
        self.assertEqual(
            event["previous_status"],
            "pending",
        )
        self.assertEqual(
            event["new_status"],
            "additional_information_required",
        )
        self.assertEqual(
            event["reviewed_by"],
            "administrator",
        )
        self.assertEqual(
            event["notes"],
            result["review_notes"],
        )

    def test_application_rejection(self):
        self.prepare_application_decision()

        code, output, error = (
            self.record_application_decision(
                command="reject",
                notes="Professional eligibility not established.",
            )
        )

        self.assertEqual(code, 0)
        self.assertEqual(error, "")

        result = json.loads(output)

        self.assertEqual(result["status"], "rejected")

        snapshot = self.application_decision_snapshot()
        event = snapshot["verification_review_events"][0]

        self.assertEqual(
            event["action"],
            "application_rejected",
        )
        self.assertEqual(
            event["previous_status"],
            "pending",
        )
        self.assertEqual(
            event["new_status"],
            "rejected",
        )
        self.assertEqual(
            event["event_id"],
            result["event_id"],
        )

    def test_application_decision_requires_reason(self):
        self.prepare_application_decision()

        for command in ("request-information", "reject"):
            with self.subTest(command=command):
                self.assert_application_decision_failure(
                    "A reason is required",
                    command=command,
                    notes="   ",
                )

    def test_application_decision_requires_reviewer(self):
        self.prepare_application_decision()

        for command in ("request-information", "reject"):
            with self.subTest(command=command):
                self.assert_application_decision_failure(
                    "Reviewer identification is required",
                    command=command,
                    reviewed_by="   ",
                )

    def test_application_decision_normalizes_values(self):
        self.prepare_application_decision()

        code, output, error = (
            self.record_application_decision(
                reviewed_by="  administrator  ",
                notes="  Additional evidence required.  ",
            )
        )

        self.assertEqual(code, 0)
        self.assertEqual(error, "")

        result = json.loads(output)

        self.assertEqual(
            result["reviewed_by"],
            "administrator",
        )
        self.assertEqual(
            result["review_notes"],
            "Additional evidence required.",
        )

    def test_application_decision_stale_revision(self):
        self.prepare_application_decision()

        for command in ("request-information", "reject"):
            with self.subTest(command=command):
                self.assert_application_decision_failure(
                    "submission revision has changed",
                    command=command,
                    revision=2,
                )

    def test_application_decision_unknown_application(self):
        self.prepare_application_decision()

        self.decision_vid = -1

        for command in ("request-information", "reject"):
            with self.subTest(command=command):
                self.assert_application_decision_failure(
                    "Verification application not found",
                    command=command,
                )

    def test_application_decision_duplicate_blocked(self):
        self.prepare_application_decision()

        code, output, error = (
            self.record_application_decision()
        )

        self.assertEqual(code, 0)
        self.assertEqual(error, "")

        for command in ("request-information", "reject"):
            with self.subTest(command=command):
                self.assert_application_decision_failure(
                    "cannot receive the requested decision",
                    command=command,
                )

    def test_application_decision_resubmission(self):
        self.prepare_application_decision()

        code, output, error = (
            self.record_application_decision()
        )

        self.assertEqual(code, 0)
        self.assertEqual(error, "")

        submit_application(
            EMAIL,
            database_path=self.path,
        )

        snapshot = self.application_decision_snapshot()
        application = snapshot["provider_verifications"][0]

        self.assertEqual(application["status"], "pending")
        self.assertEqual(application["submission_revision"], 2)

        for command in ("request-information", "reject"):
            with self.subTest(command=command):
                self.assert_application_decision_failure(
                    "submission revision has changed",
                    command=command,
                    revision=1,
                )

        code, output, error = (
            self.record_application_decision(
                command="reject",
                revision=2,
                notes="Eligibility remains unconfirmed.",
            )
        )

        self.assertEqual(code, 0)
        self.assertEqual(error, "")

        snapshot = self.application_decision_snapshot()

        self.assertEqual(
            snapshot["provider_verifications"][0]["status"],
            "rejected",
        )

        self.assertEqual(
            [
                event["action"]
                for event in snapshot["verification_review_events"]
            ],
            [
                "additional_information_requested",
                "application_rejected",
            ],
        )

    def test_application_rejection_blocks_resubmission(self):
        self.prepare_application_decision()

        code, output, error = (
            self.record_application_decision(
                command="reject",
            )
        )

        self.assertEqual(code, 0)
        self.assertEqual(error, "")

        before = self.application_decision_snapshot()

        with self.assertRaises(ValueError):
            submit_application(
                EMAIL,
                database_path=self.path,
            )

        self.assertEqual(
            self.application_decision_snapshot(),
            before,
        )

    def test_application_decision_does_not_publish(self):
        self.prepare_application_decision()

        before = self.application_decision_snapshot()

        code, output, error = (
            self.record_application_decision()
        )

        self.assertEqual(code, 0)
        self.assertEqual(error, "")

        submit_application(
            EMAIL,
            database_path=self.path,
        )

        code, output, error = (
            self.record_application_decision(
                command="reject",
                revision=2,
            )
        )

        self.assertEqual(code, 0)
        self.assertEqual(error, "")

        after = self.application_decision_snapshot()

        self.assertEqual(
            after["registrations"],
            before["registrations"],
        )
        self.assertEqual(
            after["registrations"][0]["status"],
            "hidden",
        )
        self.assertEqual(
            after["verification_approvals"],
            [],
        )

    def test_application_decision_required_arguments(self):
        self.prepare_application_decision()

        before = self.application_decision_snapshot()

        for command in ("request-information", "reject"):
            for field in ("revision", "reviewed_by", "notes"):
                with self.subTest(
                    command=command,
                    field=field,
                ):
                    with self.assertRaises(SystemExit) as result:
                        self.record_application_decision(
                            command=command,
                            **{field: None},
                        )

                    self.assertEqual(result.exception.code, 2)

        self.assertEqual(
            self.application_decision_snapshot(),
            before,
        )

    def test_empty_queue(self):
        code, output, error = self.run_cli("queue")

        self.assertEqual(code, 0)
        self.assertEqual(json.loads(output), [])
        self.assertEqual(error, "")

    def test_pending_queue(self):
        vid = self.create_application()

        code, output, error = self.run_cli("queue")

        self.assertEqual(code, 0)
        self.assertEqual(error, "")

        rows = json.loads(output)

        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["verification_id"], vid)
        self.assertEqual(rows[0]["status"], "pending")

    def test_draft_queue(self):
        vid = self.create_application(submit=False)

        code, output, error = self.run_cli(
            "queue", "--status", "draft"
        )

        self.assertEqual(code, 0)
        self.assertEqual(error, "")

        rows = json.loads(output)

        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["verification_id"], vid)
        self.assertEqual(rows[0]["status"], "draft")

    def test_queue_status_filter(self):
        self.create_application(submit=False)

        code, output, error = self.run_cli("queue")

        self.assertEqual(code, 0)
        self.assertEqual(json.loads(output), [])
        self.assertEqual(error, "")

    def test_show_application(self):
        vid = self.create_application()

        code, output, error = self.run_cli(
            "show", str(vid)
        )

        self.assertEqual(code, 0)
        self.assertEqual(error, "")

        details = json.loads(output)

        self.assertEqual(
            details["application"]["verification_id"],
            vid,
        )

        self.assertEqual(
            details["application"]["submission_revision"],
            1,
        )

        self.assertEqual(
            details["application"]["status"],
            "pending",
        )

    def test_unknown_application(self):
        code, output, error = self.run_cli(
            "show", "999999"
        )

        self.assertEqual(code, 1)
        self.assertEqual(output, "")
        self.assertIn("Application not found", error)

    def test_missing_database_not_created(self):
        missing = self.root / "missing.db"

        code, output, error = self.run_cli(
            "queue",
            database=missing,
        )

        self.assertEqual(code, 1)
        self.assertEqual(output, "")
        self.assertIn("database does not exist", error)
        self.assertFalse(missing.exists())

    def test_invalid_database(self):
        invalid = self.root / "invalid.db"
        invalid.write_text("Not a SQLite database.")

        code, output, error = self.run_cli(
            "queue",
            database=invalid,
        )

        self.assertEqual(code, 1)
        self.assertEqual(output, "")
        self.assertTrue(error.startswith("Error:"))

    def test_read_only_commands_preserve_database(self):
        vid = self.create_application()

        before = self.path.read_bytes()

        for arguments in (
            ("queue",),
            ("show", str(vid)),
        ):
            code, output, error = self.run_cli(*arguments)

            self.assertEqual(code, 0)
            self.assertEqual(error, "")

        self.assertEqual(
            self.path.read_bytes(),
            before,
        )


if __name__ == "__main__":
    unittest.main()
