"""Authenticated visitation inquiry API."""

import logging

from fastapi import APIRouter, HTTPException, Request, Response

from backend.api.auth import require_same_origin
from backend.api.registration import require_verified_email
from backend.inquiry.fields import FIELD_GROUPS
from backend.inquiry.allowance import get_allowance
from backend.inquiry.rate_limits import InquiryLimitExceeded
from backend.inquiry.forms import get_inquiry, save_inquiry
from backend.inquiry.submissions import create_submission, resolve_recipient
from backend.inquiry.notifications import notify_supervisor

router = APIRouter(prefix="/api/inquiry")
logger = logging.getLogger(__name__)


@router.get("")
def read_inquiry(request: Request, response: Response):
    response.headers["Cache-Control"] = "no-store"
    email = require_verified_email(request)

    return {
        "email": email,
        "fields": FIELD_GROUPS,
        "inquiry": get_inquiry(email),
        "allowance": get_allowance(email),
    }


@router.put("")
def update_inquiry(
    values: dict,
    request: Request,
    response: Response,
):
    response.headers["Cache-Control"] = "no-store"
    require_same_origin(request)
    email = require_verified_email(request)

    try:
        return save_inquiry(email, values)
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc


def deliver(submission_id, email):
    try:
        notify_supervisor(submission_id, email)
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc
    except Exception:
        logger.warning(
            "Inquiry notification failed: submission %s",
            submission_id,
        )
        return {
            "submission_id": submission_id,
            "email_sent": False,
            "message": "Email could not be confirmed. Please retry.",
        }

    return {
        "submission_id": submission_id,
        "email_sent": True,
    }


@router.post("/submit")
def submit_inquiry(
    values: dict,
    request: Request,
    response: Response,
):
    response.headers["Cache-Control"] = "no-store"
    require_same_origin(request)
    email = require_verified_email(request)

    try:
        submission_id = create_submission(
            email,
            values.get("supervisor_id"),
            values.get("consent"),
            form_data=values.get("form_data"),
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc

    except InquiryLimitExceeded as exc:
        raise HTTPException(
            status_code=429,
            detail=str(exc),
        ) from exc

    return deliver(submission_id, email)


@router.post("/retry/{submission_id}")
def retry_notification(
    submission_id: int,
    request: Request,
    response: Response,
):
    response.headers["Cache-Control"] = "no-store"
    require_same_origin(request)
    email = require_verified_email(request)

    return deliver(submission_id, email)


@router.get("/supervisor/{supervisor_id}")
def read_inquiry_supervisor(
    supervisor_id: int,
    response: Response,
):
    response.headers["Cache-Control"] = "no-store"

    try:
        registration = resolve_recipient(supervisor_id)
    except ValueError as exc:
        raise HTTPException(
            status_code=404,
            detail=str(exc),
        ) from exc

    name = " ".join(
        str(registration.get(field) or "").strip()
        for field in ("first_name", "middle_name", "last_name")
        if registration.get(field)
    )

    if registration.get("provider_type") == "agency":
        name = registration.get("business_name") or name

    return {
        "supervisor_id": supervisor_id,
        "name": name or "Supervisor",
    }
