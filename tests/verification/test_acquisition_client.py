"""Tests for the private acquisition extraction client."""

import json
import subprocess
import tempfile
import unittest

from pathlib import Path
from unittest.mock import patch

from backend.verification.acquisition_client import (
    extract_directory,
)


MODULE = "backend.verification.acquisition_client"

HOST = "court.example.invalid"
URL = f"https://{HOST}/providers.pdf"


class AcquisitionClientTests(unittest.TestCase):

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)

        self.root = Path(temp.name).resolve()
        self.python = self.root / ".venv" / "bin" / "python"

        self.python.parent.mkdir(parents=True)
        self.python.touch()

        self.response = {
            "status": "extracted_unverified",
            "requested_url": URL,
            "source_url": URL,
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

        patcher = patch(f"{MODULE}.subprocess.run")

        self.run = patcher.start()
        self.addCleanup(patcher.stop)

        self.set_response(self.response)

    def set_response(self, response, returncode=0):
        self.run.return_value = subprocess.CompletedProcess(
            args=[],
            returncode=returncode,
            stdout=json.dumps(response),
            stderr="",
        )

    def extract(self, **kwargs):
        options = {
            "acquisition_root": self.root,
            **kwargs,
        }

        return extract_directory(URL, HOST, **options)

    def test_successful_extraction(self):
        self.assertEqual(
            self.extract(),
            self.response,
        )

    def test_command_construction(self):
        self.extract()

        self.assertEqual(
            self.run.call_args.args[0],
            [
                str(self.python),
                "-m",
                "acquisition.verification_extract",
                "--url",
                URL,
                "--authorized-host",
                HOST,
            ],
        )

    def test_independent_working_directory(self):
        self.extract()

        self.assertEqual(
            self.run.call_args.kwargs["cwd"],
            self.root.resolve(),
        )

    def test_subprocess_does_not_use_shell(self):
        self.extract()

        self.assertFalse(
            self.run.call_args.kwargs.get("shell", False)
        )

    def test_default_timeout(self):
        self.extract()

        self.assertEqual(
            self.run.call_args.kwargs["timeout"],
            300,
        )

    def test_custom_timeout(self):
        self.extract(timeout=60)

        self.assertEqual(
            self.run.call_args.kwargs["timeout"],
            60,
        )

    def test_missing_python_environment(self):
        self.python.unlink()

        with self.assertRaisesRegex(
            RuntimeError,
            "Python environment is unavailable",
        ):
            self.extract()

        self.run.assert_not_called()

    def test_missing_url_rejected(self):
        with self.assertRaises(ValueError):
            extract_directory(
                "",
                HOST,
                acquisition_root=self.root,
            )

        self.run.assert_not_called()

    def test_missing_hostname_rejected(self):
        with self.assertRaises(ValueError):
            extract_directory(
                URL,
                "",
                acquisition_root=self.root,
            )

        self.run.assert_not_called()

    def test_extraction_timeout(self):
        self.run.side_effect = subprocess.TimeoutExpired(
            cmd="verification_extract",
            timeout=300,
        )

        with self.assertRaisesRegex(
            RuntimeError,
            "extraction timed out",
        ):
            self.extract()

    def test_subprocess_start_failure(self):
        self.run.side_effect = OSError("Unable to execute")

        with self.assertRaisesRegex(
            RuntimeError,
            "Unable to start acquisition extraction",
        ):
            self.extract()

    def test_invalid_json_response(self):
        self.run.return_value = subprocess.CompletedProcess(
            args=[],
            returncode=0,
            stdout="Not JSON",
            stderr="",
        )

        with self.assertRaisesRegex(
            RuntimeError,
            "Invalid acquisition extraction response",
        ):
            self.extract()

    def test_non_object_response_rejected(self):
        self.set_response([])

        with self.assertRaises(RuntimeError):
            self.extract()

    def test_extraction_failure(self):
        self.set_response(
            {
                "status": "extraction_failed",
                "error": "Download failed",
            },
            returncode=1,
        )

        with self.assertRaisesRegex(
            RuntimeError,
            "Directory extraction failed",
        ):
            self.extract()

    def test_unexpected_status_rejected(self):
        self.set_response({
            **self.response,
            "status": "approved",
        })

        with self.assertRaisesRegex(
            RuntimeError,
            "Unexpected acquisition extraction status",
        ):
            self.extract()

    def test_requested_url_mismatch(self):
        self.set_response({
            **self.response,
            "requested_url":
                "https://different.example.invalid/list.pdf",
        })

        with self.assertRaisesRegex(
            RuntimeError,
            "source URL mismatch",
        ):
            self.extract()

    def test_html_extraction_supported(self):
        self.set_response({
            **self.response,
            "extraction_method": "html",
            "content_type": "text/html",
        })

        self.assertEqual(
            self.extract()["extraction_method"],
            "html",
        )

    def test_unsupported_extraction_method(self):
        self.set_response({
            **self.response,
            "extraction_method": "unsupported",
        })

        with self.assertRaisesRegex(
            RuntimeError,
            "Unsupported acquisition extraction method",
        ):
            self.extract()

    def test_invalid_records_rejected(self):
        self.set_response({
            **self.response,
            "records": "invalid",
        })

        with self.assertRaises(RuntimeError):
            self.extract()

    def test_non_object_provider_rejected(self):
        self.set_response({
            **self.response,
            "records": ["Example Provider"],
        })

        with self.assertRaises(RuntimeError):
            self.extract()

    def test_record_count_mismatch(self):
        self.set_response({
            **self.response,
            "record_count": 99,
        })

        with self.assertRaisesRegex(
            RuntimeError,
            "Invalid acquisition provider records",
        ):
            self.extract()

    def test_empty_extraction_supported(self):
        self.set_response({
            **self.response,
            "records": [],
            "record_count": 0,
        })

        self.assertEqual(
            self.extract()["records"],
            [],
        )

    def test_invalid_document_fingerprint(self):
        for digest in (
            None,
            "",
            "a" * 63,
            "z" * 64,
        ):
            with self.subTest(digest=digest):
                self.set_response({
                    **self.response,
                    "content_sha256": digest,
                })

                with self.assertRaisesRegex(
                    RuntimeError,
                    "Invalid acquisition document fingerprint",
                ):
                    self.extract()

    def test_missing_source_provenance(self):
        self.set_response({
            **self.response,
            "source_url": None,
        })

        with self.assertRaisesRegex(
            RuntimeError,
            "Missing acquisition source provenance",
        ):
            self.extract()

    def test_records_remain_unverified(self):
        result = self.extract()

        self.assertEqual(
            result["status"],
            "extracted_unverified",
        )

        self.assertNotIn("approved_at", result)
        self.assertNotIn("verification_method", result)


if __name__ == "__main__":
    unittest.main()
