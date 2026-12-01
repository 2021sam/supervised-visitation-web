"""Private administrator credential viewing and review API."""

from typing import Literal

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Request,
    Response,
)
from pydantic import BaseModel, Field

from backend.administration.authorization import (
    require_administrator,
)
from backend.api.auth import require_same_origin
from backend.verification.document_retrieval import (
    retrieve_document,
)
from backend.verification.document_review import (
    review_document,
)


router = APIRouter(
    prefix="/api/admin",
    dependencies=[Depends(require_administrator)],
)


class CredentialDecision(BaseModel):
    decision: Literal["accepted", "rejected"]
    expected_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    expected_submission_revision: int = Field(ge=0)
    notes: str | None = Field(default=None, max_length=4000)


@router.get(
    "/applications/{verification_id}/documents/{document_id}"
)
def view_credential(
    verification_id: int,
    document_id: int,
):
    try:
        document = retrieve_document(
            verification_id,
            document_id,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=404,
            detail="Credential document is unavailable.",
            headers={"Cache-Control": "no-store"},
        ) from exc

    extensions = {
        "application/pdf": "pdf",
        "image/jpeg": "jpg",
        "image/png": "png",
    }

    content_type = document["content_type"]
    extension = extensions.get(content_type)

    if extension is None:
        raise HTTPException(
            status_code=415,
            detail="Unsupported credential format.",
        )

    return Response(
        content=document["data"],
        media_type=content_type,
        headers={
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
            "Content-Security-Policy": "sandbox",
            "Content-Disposition": (
                f'inline; filename="credential-{document_id}.{extension}"'
            ),
            "X-Document-SHA256": document["sha256"],
        },
    )


@router.post(
    "/applications/{verification_id}/documents/{document_id}/review"
)
def decide_credential(
    verification_id: int,
    document_id: int,
    payload: CredentialDecision,
    request: Request,
    response: Response,
    email: str = Depends(require_administrator),
):
    response.headers["Cache-Control"] = "no-store"

    require_same_origin(request)

    if payload.decision == "rejected" and not (
        payload.notes and payload.notes.strip()
    ):
        raise HTTPException(
            status_code=422,
            detail="A rejection reason is required.",
        )

    try:
        return review_document(
            verification_id,
            document_id,
            payload.expected_sha256,
            payload.decision,
            email,
            notes=payload.notes,
            expected_submission_revision=(
                payload.expected_submission_revision
            ),
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc
