"""Private client for the existing acquisition extraction CLI."""

import json
import re
import subprocess

from pathlib import Path

from backend.registration.database import PROJECT_ROOT


ACQUISITION_ROOT = PROJECT_ROOT.parent / "supervised-visitation"

EXTRACTION_TIMEOUT = 300


def extract_directory(
    url,
    authorized_host,
    *,
    acquisition_root=ACQUISITION_ROOT,
    timeout=EXTRACTION_TIMEOUT,
):
    """Return unverified candidates from an authorized court source."""

    root = Path(acquisition_root).resolve()
    python = root / ".venv" / "bin" / "python"

    if not python.is_file():
        raise RuntimeError(
            "Acquisition Python environment is unavailable."
        )

    if not isinstance(url, str) or not url.strip():
        raise ValueError("Directory URL is required.")

    if (
        not isinstance(authorized_host, str)
        or not authorized_host.strip()
    ):
        raise ValueError("Authorized court hostname is required.")

    command = [
        str(python),
        "-m",
        "acquisition.verification_extract",
        "--url",
        url,
        "--authorized-host",
        authorized_host,
    ]

    try:
        process = subprocess.run(
            command,
            cwd=root,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )

    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(
            "Directory extraction timed out."
        ) from exc

    except OSError as exc:
        raise RuntimeError(
            "Unable to start acquisition extraction."
        ) from exc

    try:
        result = json.loads(process.stdout)

    except json.JSONDecodeError as exc:
        raise RuntimeError(
            "Invalid acquisition extraction response."
        ) from exc

    if not isinstance(result, dict):
        raise RuntimeError(
            "Invalid acquisition extraction response."
        )

    if process.returncode != 0:
        error = str(result.get("error") or "")

        http_error = re.search(
            r"Client error '([0-9]{3} [^']+)'",
            error,
        )

        if http_error:
            raise RuntimeError(
                f"Directory retrieval failed: HTTP {http_error.group(1)}."
            )

        raise RuntimeError(
            "Directory extraction failed."
        )

    if result.get("status") != "extracted_unverified":
        raise RuntimeError(
            "Unexpected acquisition extraction status."
        )

    if result.get("requested_url") != url:
        raise RuntimeError(
            "Acquisition source URL mismatch."
        )

    if result.get("extraction_method") not in (
        "docling",
        "html",
    ):
        raise RuntimeError(
            "Unsupported acquisition extraction method."
        )

    records = result.get("records")

    if (
        not isinstance(records, list)
        or not all(isinstance(record, dict) for record in records)
        or result.get("record_count") != len(records)
    ):
        raise RuntimeError(
            "Invalid acquisition provider records."
        )

    digest = result.get("content_sha256")

    if (
        not isinstance(digest, str)
        or not re.fullmatch(r"[a-f0-9]{64}", digest)
    ):
        raise RuntimeError(
            "Invalid acquisition document fingerprint."
        )

    if (
        not isinstance(result.get("source_url"), str)
        or not result["source_url"]
    ):
        raise RuntimeError(
            "Missing acquisition source provenance."
        )

    return result
