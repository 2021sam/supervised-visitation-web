"""Private administrator application review API."""

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Response,
)

from backend.administration.authorization import (
    require_administrator,
)
from backend.verification.review_queue import (
    list_applications,
    get_review_details,
)


router = APIRouter(
    prefix="/api/admin",
    dependencies=[Depends(require_administrator)],
)


@router.get("/session")
def administrator_session(
    response: Response,
    email: str = Depends(require_administrator),
):
    response.headers["Cache-Control"] = "no-store"

    return {
        "authorized": True,
        "email": email,
    }


@router.get("/applications")
def applications(
    response: Response,
    status: str = "pending",
):
    response.headers["Cache-Control"] = "no-store"

    try:
        records = list_applications(status=status)
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc

    return {"applications": records}


@router.get("/applications/{verification_id}")
def application_details(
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

    return details
