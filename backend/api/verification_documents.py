"""Authenticated professional credential upload endpoints."""

from fastapi import APIRouter, HTTPException, Request, Response
from starlette.concurrency import run_in_threadpool

from backend.api.auth import require_same_origin
from backend.api.registration import require_verified_email
from backend.verification.documents import (
    list_documents,
    save_document,
)
from backend.verification.storage import MAX_UPLOAD_BYTES


router = APIRouter(prefix="/api/verification")


@router.get("/documents")
def read_documents(request: Request, response: Response):
    response.headers["Cache-Control"] = "no-store"

    email = require_verified_email(request)

    return {
        "documents": list_documents(email),
    }


async def read_upload(request):
    data = bytearray()

    async for chunk in request.stream():
        if len(data) + len(chunk) > MAX_UPLOAD_BYTES:
            raise HTTPException(
                status_code=413,
                detail="Document must not exceed 10 MB.",
            )

        data.extend(chunk)

    if not data:
        raise HTTPException(
            status_code=422,
            detail="Select a credential document.",
        )

    return bytes(data)


@router.put("/documents/{document_type}")
async def upload_document(
    document_type: str,
    request: Request,
    response: Response,
):
    response.headers["Cache-Control"] = "no-store"

    require_same_origin(request)
    email = require_verified_email(request)

    data = await read_upload(request)

    try:
        documents = await run_in_threadpool(
            save_document,
            email,
            document_type,
            data,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc

    return {
        "documents": documents,
    }
