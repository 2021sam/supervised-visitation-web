"""Reuse previously validated acquisition documents."""

from hashlib import sha256
from pathlib import Path

from backend.importers.supervisors import SOURCE


def registry_document_evidence(record, source_path=SOURCE):
    path = (
        Path(source_path).resolve().parent
        / "documents"
        / "validated"
        / f'{int(record["result_id"])}.pdf'
    )

    if not path.is_file():
        return None

    content = path.read_bytes()

    if not content.startswith(b"%PDF-"):
        return None

    return {
        "source_url": record["source_url"],
        "content_sha256": sha256(content).hexdigest(),
        "extraction_method": "docling",
    }
