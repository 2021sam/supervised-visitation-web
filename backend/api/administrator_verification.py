"""Private administrator professional verification endpoints."""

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
from backend.verification.identity import record_identity_check
from backend.verification.qualifications import (
    record_qualification_check,
)
from backend.verification.requirements import (
    required_qualifications,
)
from backend.verification.review_queue import get_review_details


router = APIRouter(
    prefix="/api/admin",
    dependencies=[Depends(require_administrator)],
)


class IdentityDecision(BaseModel):
    expected_submission_revision: int = Field(gt=0)
    status: Literal["verified", "failed", "inconclusive"]
    review_notes: str = Field(min_length=1, max_length=4000)
    verified_first_name: str | None = Field(
        default=None, max_length=200
    )
    verified_middle_name: str | None = Field(
        default=None, max_length=200
    )
    verified_last_name: str | None = Field(
        default=None, max_length=200
    )


class QualificationDecision(BaseModel):
    expected_submission_revision: int = Field(gt=0)
    qualification_type: str = Field(max_length=100)
    status: Literal[
        "confirmed",
        "failed",
        "inconclusive",
        "not_applicable",
    ]
    review_notes: str = Field(min_length=1, max_length=4000)
    evidence_reference: str | None = Field(
        default=None, max_length=2000
    )
    valid_until: str | None = Field(
        default=None, max_length=10
    )


@router.get(
    "/applications/{verification_id}/requirements"
)
def application_requirements(
    verification_id: int,
    response: Response,
):
    response.headers["Cache-Control"] = "no-store"

    details = get_review_details(verification_id)

    if details is None:
        raise HTTPException(
            status_code=404,
            detail="Application not found.",
        )

    application = details["application"]
    profile = details["profile"]

    if profile is None:
        raise HTTPException(
            status_code=422,
            detail="Provider profile not found.",
        )

    method = (
        "credential_review"
        if application["court_listed"] == "no"
        else "court_directory"
    )

    try:
        qualifications = required_qualifications(
            application["state_code"],
            method,
            profile["provider_type"],
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc

    return {
        "verification_method": method,
        "identity_required": True,
        "court_evidence_required": method == "court_directory",
        "qualification_requirements": qualifications,
        "policy_configured": qualifications is not None,
    }


@router.post(
    "/applications/{verification_id}/identity"
)
def identity_decision(
    verification_id: int,
    payload: IdentityDecision,
    request: Request,
    response: Response,
    email: str = Depends(require_administrator),
):
    response.headers["Cache-Control"] = "no-store"
    require_same_origin(request)

    try:
        return record_identity_check(
            verification_id,
            reviewed_by=email,
            **payload.model_dump(),
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc


@router.post(
    "/applications/{verification_id}/qualifications"
)
def qualification_decision(
    verification_id: int,
    payload: QualificationDecision,
    request: Request,
    response: Response,
    email: str = Depends(require_administrator),
):
    response.headers["Cache-Control"] = "no-store"
    require_same_origin(request)

    try:
        return record_qualification_check(
            verification_id,
            reviewed_by=email,
            **payload.model_dump(),
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc
