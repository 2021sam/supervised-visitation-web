"""Private administrator court directory verification endpoints."""

import sqlite3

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
from backend.verification.court_evidence import (
    record_court_evidence,
)
from backend.verification.review_candidates import (
    get_review_candidates,
)


router = APIRouter(
    prefix="/api/admin",
    dependencies=[Depends(require_administrator)],
)


class CourtEvidenceDecision(BaseModel):
    expected_submission_revision: int = Field(gt=0)
    court_name: str = Field(min_length=1, max_length=300)
    state_code: str = Field(pattern=r"^[A-Z]{2}$")
    county: str | None = Field(default=None, max_length=200)
    source_url: str = Field(min_length=1, max_length=2048)
    authorized_host: str = Field(min_length=1, max_length=253)
    listed_name: str = Field(min_length=1, max_length=300)
    listed_phone: str | None = Field(default=None, max_length=100)
    listed_email: str | None = Field(default=None, max_length=320)
    review_notes: str = Field(min_length=1, max_length=4000)


@router.get(
    "/applications/{verification_id}/candidates"
)
def acquisition_candidates(
    verification_id: int,
    response: Response,
):
    response.headers["Cache-Control"] = "no-store"

    try:
        return get_review_candidates(verification_id)

    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc

    except (sqlite3.Error, OSError) as exc:
        raise HTTPException(
            status_code=503,
            detail="Acquisition registry is unavailable.",
        ) from exc


@router.post(
    "/applications/{verification_id}/court-evidence"
)
def confirm_court_listing(
    verification_id: int,
    payload: CourtEvidenceDecision,
    request: Request,
    response: Response,
    email: str = Depends(require_administrator),
):
    response.headers["Cache-Control"] = "no-store"

    require_same_origin(request)

    try:
        return record_court_evidence(
            verification_id,
            reviewed_by=email,
            extraction_method="manual",
            **payload.model_dump(),
        )

    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc
