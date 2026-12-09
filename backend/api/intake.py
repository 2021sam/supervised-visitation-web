"""Authenticated visitation intake API."""

import logging

from fastapi import APIRouter, HTTPException, Request, Response

from backend.api.auth import require_same_origin
from backend.api.registration import require_verified_email
from backend.intake.notifications import notify_client
from backend.intake.access import read_intake
from backend.intake.forms import save_intake

router = APIRouter(prefix="/api/intake")
logger = logging.getLogger(__name__)


@router.post("/{submission_id}/authorize")
def authorize(
    submission_id: int,
    request: Request,
    response: Response,
):
    response.headers["Cache-Control"] = "no-store"
    require_same_origin(request)
    email = require_verified_email(request)

    try:
        notify_client(submission_id, email)
    except ValueError as exc:
        raise HTTPException(
            status_code=403,
            detail=str(exc),
        ) from exc
    except Exception:
        logger.warning(
            "Intake authorization or delivery failed: %s",
            submission_id,
        )
        raise HTTPException(
            status_code=503,
            detail="Unable to complete authorization. Please retry.",
        )

    return {
        "submission_id": submission_id,
        "authorized": True,
        "email_sent": True,
    }


@router.get("/{submission_id}")
def get_intake(
    submission_id: int,
    request: Request,
    response: Response,
):
    response.headers["Cache-Control"] = "no-store"
    email = require_verified_email(request)

    try:
        return read_intake(submission_id, email)
    except ValueError as exc:
        raise HTTPException(
            status_code=404,
            detail="Intake not available.",
        ) from exc


@router.put("/{submission_id}")
def update_intake(
    submission_id: int,
    values: dict,
    request: Request,
    response: Response,
):
    response.headers["Cache-Control"] = "no-store"
    require_same_origin(request)
    email = require_verified_email(request)

    try:
        read_intake(submission_id, email)
    except ValueError as exc:
        raise HTTPException(
            status_code=404,
            detail="Intake not available.",
        ) from exc

    try:
        return save_intake(submission_id, email, values)
    except PermissionError as exc:
        raise HTTPException(
            status_code=403,
            detail=str(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc


@router.post("/{submission_id}/submit")
def submit(
    submission_id: int,
    values: dict,
    request: Request,
    response: Response,
):
    from backend.intake.submissions import submit_intake
    from backend.intake.notifications import notify_supervisor

    response.headers["Cache-Control"] = "no-store"
    require_same_origin(request)
    email = require_verified_email(request)

    try:
        read_intake(submission_id, email)
    except ValueError as exc:
        raise HTTPException(
            status_code=404,
            detail="Intake not available.",
        ) from exc

    try:
        submit_intake(submission_id, email, values)
    except PermissionError as exc:
        raise HTTPException(
            status_code=403, detail=str(exc)
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=422, detail=str(exc)
        ) from exc

    try:
        notify_supervisor(submission_id, email)
    except Exception:
        logger.warning(
            "Intake notification failed: %s",
            submission_id,
        )

    return read_intake(submission_id, email)
