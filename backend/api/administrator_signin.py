"""Passwordless administrator review-link authentication."""

from fastapi import APIRouter, HTTPException, Request, Response

from backend.api.auth import (
    COOKIE_NAME,
    VerificationRequest,
    require_same_origin,
)
from backend.administration.database import DATABASE_PATH as ADMIN_DATABASE

from backend.auth.sessions import (
    create_session,
    revoke_session,
    SESSION_LIFETIME_SECONDS,
)
from backend.administration.review_tokens import (
    consume_review_token,
)


router = APIRouter(prefix="/api/admin")


@router.post("/signin")
def administrator_signin(
    payload: VerificationRequest,
    request: Request,
    response: Response,
):
    response.headers["Cache-Control"] = "no-store"

    require_same_origin(request)

    result = consume_review_token(payload.token)

    if result is None:
        raise HTTPException(
            status_code=400,
            detail="Review link is invalid, expired or already used.",
        )

    session_token = create_session(result["email"], ADMIN_DATABASE)

    previous_token = request.cookies.get(COOKIE_NAME)

    if previous_token:
        revoke_session(previous_token)
        revoke_session(previous_token, ADMIN_DATABASE)

    response.set_cookie(
        key=COOKIE_NAME,
        value=session_token,
        max_age=SESSION_LIFETIME_SECONDS,
        httponly=True,
        secure=True,
        samesite="lax",
        path="/",
    )

    return {
        "authorized": True,
        "email": result["email"],
        "verification_id": result["verification_id"],
    }
