"""Public legal document access."""

from contextlib import closing
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import PlainTextResponse

from backend.registration.database import connect
from backend.legal.rendering import render_document
from backend.legal.agreements import current_agreement

router = APIRouter(prefix="/api/legal", tags=["legal"])

LEGAL_DIRECTORY = Path(__file__).resolve().parents[2] / "legal"

DOCUMENTS = {
    "terms": "terms-of-use.md",
    "privacy": "privacy-policy.md",
    "verification": "verification-disclaimer.md",
    "safety": "safety-guidelines.md",
    "supervisor-agreement": "supervisor-agreement.md",
}


@router.get("/{document}", response_class=PlainTextResponse)
def get_document(document: str):
    filename = DOCUMENTS.get(document)

    if filename is None:
        raise HTTPException(
            status_code=404,
            detail="Legal document not found.",
        )

    with closing(connect()) as db:
        if document == "supervisor-agreement":
            content = current_agreement(db)["text"]
        else:
            content = render_document(
                (LEGAL_DIRECTORY / filename).read_text(
                    encoding="utf-8"
                ),
                db,
            )

    return PlainTextResponse(
        content,
        headers={"Cache-Control": "no-store"},
    )
