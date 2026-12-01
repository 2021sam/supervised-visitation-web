"""Authenticated professional verification API."""

from fastapi import (
    APIRouter,
    BackgroundTasks,
    HTTPException,
    Request,
    Response,
)

from backend.api.auth import require_same_origin
from backend.api.registration import require_verified_email
from backend.api.states import STATES
from backend.verification.applications import (
    get_application,
    save_application,
)


from backend.verification.automatic_confirmation import confirm_saved_directory
from backend.verification.submission import submit_application
from backend.verification.submission_notification import (
    notify_saved_submission,
)


router = APIRouter(prefix="/api/verification")

STATE_CODES = {
    state["state_code"] for state in STATES
}

EDITABLE_FIELDS = {
    "court_listed",
    "state_code",
    "court_directory_url",
}


@router.get("/application")
def read_application(request: Request, response: Response):
    response.headers["Cache-Control"] = "no-store"

    email = require_verified_email(request)

    return {
        "application": get_application(email),
    }


@router.patch("/application")
def update_application(
    values: dict,
    request: Request,
    response: Response,
    background_tasks: BackgroundTasks,
):
    response.headers["Cache-Control"] = "no-store"

    require_same_origin(request)
    email = require_verified_email(request)

    if set(values) - EDITABLE_FIELDS:
        raise HTTPException(
            status_code=422,
            detail="Invalid verification fields.",
        )

    court_listed = values.get("court_listed")
    state_code = values.get("state_code")
    court_directory_url = values.get("court_directory_url")

    if not isinstance(court_listed, str):
        raise HTTPException(
            status_code=422,
            detail="Select a verification pathway.",
        )

    if (
        not isinstance(state_code, str)
        or state_code not in STATE_CODES
    ):
        raise HTTPException(
            status_code=422,
            detail="Select a valid state.",
        )

    previous = get_application(email)

    try:
        application = save_application(
            email,
            court_listed,
            state_code,
            court_directory_url,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc

    saved_url = application.get("court_directory_url")
    previous_url = (previous or {}).get("court_directory_url")

    if (
        saved_url
        and saved_url != previous_url
        and application["status"] in (
            "draft", "additional_information_required"
        )
    ):
        try:
            application = submit_application(email)
        except ValueError as exc:
            raise HTTPException(
                status_code=422,
                detail=str(exc),
            ) from exc

        background_tasks.add_task(
            notify_saved_submission,
            email,
        )

        background_tasks.add_task(
            confirm_saved_directory,
            email,
            saved_url,
        )

    elif (
        saved_url
        and saved_url != previous_url
        and application["status"] == "pending"
    ):
        background_tasks.add_task(
            confirm_saved_directory,
            email,
            saved_url,
        )

    return {
        "application": application,
    }



@router.post("/submit")
def submit_verification(
    request: Request,
    response: Response,
    background_tasks: BackgroundTasks,
):
    response.headers["Cache-Control"] = "no-store"

    require_same_origin(request)
    email = require_verified_email(request)

    try:
        application = submit_application(email)
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc

    background_tasks.add_task(
        notify_saved_submission,
        email,
    )

    return {
        "application": application,
    }


@router.get("/court-match")
def read_court_match(request: Request, response: Response):
    from backend.verification.automatic_matching import (
        search_saved_profile,
    )

    response.headers["Cache-Control"] = "no-store"
    email = require_verified_email(request)

    return search_saved_profile(email)
