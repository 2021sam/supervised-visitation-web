"""Authorization for private administrative endpoints."""

from fastapi import HTTPException, Request

from backend.api.auth import COOKIE_NAME
from backend.auth.sessions import get_session_email
from backend.administration.database import DATABASE_PATH as ADMIN_DATABASE
from backend.administration.allowlist import (
    is_administrator,
    administrator_emails,
)


def is_local_request(request: Request) -> bool:
    """Identify direct localhost requests."""

    local_hosts = ("localhost", "127.0.0.1", "::1")

    forwarded = any(
        name.lower().startswith("x-forwarded-")
        or name.lower() in ("forwarded", "x-real-ip")
        for name in request.headers
    )

    return (
        request.client is not None
        and request.client.host in ("127.0.0.1", "::1")
        and request.url.hostname in local_hosts
        and not forwarded
    )


def require_local_administrator(request: Request) -> str:
    """Restrict sensitive settings to direct localhost access."""

    if not is_local_request(request):
        raise HTTPException(
            status_code=403,
            detail="Local administrator access required.",
        )

    return require_administrator(request)


def require_administrator(request: Request) -> str:
    """Return the authenticated administrator email."""

    if is_local_request(request):
        administrators = sorted(administrator_emails())
        if administrators:
            return administrators[0]
        raise HTTPException(
            status_code=403,
            detail="Administrator email is not configured.",
        )

    token = request.cookies.get(COOKIE_NAME)
    email = get_session_email(token, ADMIN_DATABASE)

    if not email:
        raise HTTPException(
            status_code=401,
            detail="Authentication required.",
        )

    if not is_administrator(email):
        raise HTTPException(
            status_code=403,
            detail="Administrator access required.",
        )

    return email
