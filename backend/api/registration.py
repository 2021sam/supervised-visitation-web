"""Authenticated provider registration API."""

import sqlite3

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request, Response

from backend.api.auth import COOKIE_NAME, require_same_origin
from backend.auth.sessions import get_session_email
from backend.auth.account_closure import revoke_account_credentials
from backend.registration.account_lifecycle import get_account_purpose

from backend.registration.profiles import get_profile, save_profile
from backend.registration.updates import update_registration
from backend.registration.contact_status import get_contact_status
from backend.verification.profile_protection import (
    ProtectedProfileError,
    PROTECTED_FIELDS,
)


router = APIRouter(prefix="/api/registration")


def require_verified_email(request):
    email = get_session_email(
        request.cookies.get(COOKIE_NAME)
    )

    if not email or get_account_purpose(email) == "restore":
        raise HTTPException(
            status_code=401,
            detail="Please sign in first.",
        )

    return email


@router.get("/profile")
def read_profile(request: Request, response: Response):
    response.headers["Cache-Control"] = "no-store"
    email = require_verified_email(request)

    profile = get_profile(email)

    return {
        "account_email": email,
        "profile": profile,
        "contact_status": get_contact_status(profile),
    }


@router.patch("/profile")
def update_profile(
    values: dict,
    request: Request,
    response: Response,
    background_tasks: BackgroundTasks,
):
    response.headers["Cache-Control"] = "no-store"

    require_same_origin(request)
    email = require_verified_email(request)

    existing = get_profile(email)

    if existing and existing["status"] == "deleted":
        raise HTTPException(
            status_code=409,
            detail="This registration has been deleted.",
        )

    for field, value in values.items():
        if field == "preferred_locations":
            if not isinstance(value, list):
                raise HTTPException(
                    status_code=422,
                    detail="Preferred locations must be a list.",
                )
            continue

        if value is not None and not isinstance(
            value, (str, int, float, bool)
        ):
            raise HTTPException(
                status_code=422,
                detail="Invalid profile field value.",
            )

    try:
        profile, published = update_registration(
            email, lambda: save_profile(email, values)
        )
    except ProtectedProfileError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc
    except (ValueError, sqlite3.IntegrityError, OverflowError):
        raise HTTPException(
            status_code=422,
            detail="Invalid profile information.",
        )

    if existing and any(
        existing[field] != profile[field]
        for field in (*PROTECTED_FIELDS, "county")
    ):
        from backend.verification.applications import get_application
        from backend.verification.automatic_confirmation import confirm_saved_directory

        application = get_application(email)

        if (
            application
            and application["status"] == "pending"
            and application["court_listed"] == "yes"
            and application["court_directory_url"]
        ):
            background_tasks.add_task(
                confirm_saved_directory,
                email,
                application["court_directory_url"],
            )

    return {
        "account_email": email,
        "profile": profile,
        "publication_success": published,
    }


@router.patch("/profile/contact-visibility")
def update_contact_visibility(
    values: dict,
    request: Request,
    response: Response,
):
    from backend.registration.contact_visibility import save_contact_visibility

    response.headers["Cache-Control"] = "no-store"
    require_same_origin(request)
    email = require_verified_email(request)

    try:
        _, published = update_registration(
            email,
            lambda: save_contact_visibility(
                email,
                values.get("field"),
                values.get("visibility"),
            ),
        )
    except (ValueError, sqlite3.IntegrityError) as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc

    profile = get_profile(email)

    return {
        "account_email": email,
        "profile": profile,
        "contact_status": get_contact_status(profile),
        "publication_success": published,
    }


@router.put("/photo")
async def upload_photo(request: Request, response: Response):
    from starlette.concurrency import run_in_threadpool
    from backend.registration.photos import (
        MAX_UPLOAD_BYTES,
        process_photo,
    )
    from backend.registration.photo_storage import save_photo

    response.headers["Cache-Control"] = "no-store"
    require_same_origin(request)
    email = require_verified_email(request)

    data = bytearray()

    async for chunk in request.stream():
        if len(data) + len(chunk) > MAX_UPLOAD_BYTES:
            raise HTTPException(
                status_code=413,
                detail="Maximum photo size is 5 MB.",
            )
        data.extend(chunk)

    try:
        photo = await run_in_threadpool(
            process_photo, bytes(data)
        )
        _, published = await run_in_threadpool(
            update_registration,
            email,
            lambda: save_photo(email, photo),
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc

    return {
        "profile_photo": photo,
        "publication_success": published,
    }


@router.delete("/photo")
def remove_photo(request: Request, response: Response):
    from backend.registration.photo_storage import save_photo

    response.headers["Cache-Control"] = "no-store"
    require_same_origin(request)
    email = require_verified_email(request)

    try:
        _, published = update_registration(
            email, lambda: save_photo(email, None)
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc

    return {
        "profile_photo": None,
        "publication_success": published,
    }


@router.post("/profile/action")
def profile_action(
    values: dict,
    request: Request,
    response: Response,
):
    import logging
    import os

    from backend.registration.publication import publish_action

    response.headers["Cache-Control"] = "no-store"

    require_same_origin(request)
    email = require_verified_email(request)

    action = values.get("action")

    if action not in ("publish", "publish_with_contact", "hide", "delete"):
        raise HTTPException(
            status_code=422,
            detail="Invalid profile action.",
        )

    if (
        action in ("publish", "publish_with_contact")
        and os.environ.get("PROFILE_PUBLICATION_ENABLED") != "1"
    ):
        raise HTTPException(
            status_code=503,
            detail="Profile publication is not yet enabled.",
        )

    if action == "delete":
        revoke_account_credentials(email)

    try:
        profile = publish_action(email, action)
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc
    except Exception as exc:
        logging.getLogger(__name__).exception(
            "Profile publication failed"
        )
        raise HTTPException(
            status_code=503,
            detail="Unable to update the directory. Please try again.",
        ) from exc

    if action == "delete":
        revoke_account_credentials(email)
        response.delete_cookie(
            key=COOKIE_NAME,
            path="/",
            httponly=True,
            secure=True,
            samesite="lax",
        )

    return {
        "account_email": email,
        "profile": profile,
    }


@router.get("/profile/agreement")
def read_agreement(request: Request, response: Response):
    from backend.registration.agreements import get_agreement

    response.headers["Cache-Control"] = "no-store"
    email = require_verified_email(request)

    try:
        return get_agreement(email)
    except ValueError as exc:
        raise HTTPException(
            status_code=422, detail=str(exc)
        ) from exc


@router.post("/profile/agreement")
def save_agreement(
    values: dict,
    request: Request,
    response: Response,
):
    from backend.registration.agreements import accept_agreement

    response.headers["Cache-Control"] = "no-store"
    require_same_origin(request)
    email = require_verified_email(request)

    try:
        return accept_agreement(email, values)
    except ValueError as exc:
        raise HTTPException(
            status_code=422, detail=str(exc)
        ) from exc
