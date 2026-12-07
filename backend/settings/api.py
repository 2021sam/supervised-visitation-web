"""Administrator business settings API."""

from contextlib import closing
from urllib.parse import urlsplit
import re

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Request,
    Response,
)
from pydantic import BaseModel, Field

from backend.administration.authorization import require_local_administrator
from backend.administration.database import connect
from backend.settings.business import get_settings, save_settings


router = APIRouter(
    prefix="/api/admin/settings",
    dependencies=[Depends(require_local_administrator)],
)


class BusinessSettings(BaseModel):
    business_name: str = Field(min_length=1, max_length=200)
    legal_operator: str = Field(min_length=1, max_length=200)
    business_structure: str = Field(min_length=1, max_length=100)
    website_name: str = Field(min_length=1, max_length=200)
    website_url: str = Field(min_length=1, max_length=500)
    contact_email: str = Field(min_length=3, max_length=254)


def validate_settings(values):
    for key, value in values.items():
        if not value.strip() or any(ord(c) < 32 for c in value):
            raise ValueError(f"Invalid {key}.")

    email = values["contact_email"].strip()

    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise ValueError("Invalid contact email.")

    url = urlsplit(values["website_url"].strip())

    if (
        url.scheme != "https"
        or not url.hostname
        or url.username
        or url.password
        or url.query
        or url.fragment
        or any(c.isspace() for c in values["website_url"].strip())
    ):
        raise ValueError("A valid HTTPS website URL is required.")


@router.get("/business")
def read_business_settings(response: Response):
    response.headers["Cache-Control"] = "no-store"

    with closing(connect()) as db:
        return get_settings(db)


@router.put("/business")
def update_business_settings(
    payload: BusinessSettings,
    request: Request,
    response: Response,
):
    expected_origin = f"{request.url.scheme}://{request.url.netloc}"

    if request.headers.get("origin") != expected_origin:
        raise HTTPException(
            status_code=403,
            detail="Request origin not allowed.",
        )
    response.headers["Cache-Control"] = "no-store"

    values = payload.model_dump()

    try:
        validate_settings(values)

        with closing(connect()) as db, db:
            return save_settings(db, values)

    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc


public_router = APIRouter(
    prefix="/api/settings",
    tags=["public-settings"],
)


@public_router.get("/business")
def public_business_settings(response: Response):
    response.headers["Cache-Control"] = "no-store"

    with closing(connect()) as db:
        return get_settings(db)
