"""Private administrator application decision endpoints."""

from typing import Literal

from fastapi import (
    APIRouter,
    BackgroundTasks,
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
from backend.verification.decision_notification import (
    notify_saved_decision,
)
from backend.verification.application_approval import (
    approve_application,
)
from backend.verification.application_review import (
    review_application,
)


router = APIRouter(
    prefix="/api/admin",
    dependencies=[Depends(require_administrator)],
)


class ApplicationDecision(BaseModel):
    expected_submission_revision: int = Field(gt=0)
    decision: Literal[
        "approved",
        "rejected",
        "additional_information_required",
    ]
    verification_method: Literal[
        "court_directory",
        "credential_review",
    ] | None = None
    notes: str | None = Field(
        default=None,
        max_length=4000,
    )


@router.post(
    "/applications/{verification_id}/decision"
)
def decide_application(
    verification_id: int,
    payload: ApplicationDecision,
    request: Request,
    response: Response,
    background_tasks: BackgroundTasks,
    email: str = Depends(require_administrator),
):
    response.headers["Cache-Control"] = "no-store"
    require_same_origin(request)

    try:
        if payload.decision == "approved":
            if payload.verification_method is None:
                raise ValueError(
                    "Verification method is required."
                )

            result = approve_application(
                verification_id,
                expected_submission_revision=(
                    payload.expected_submission_revision
                ),
                verification_method=payload.verification_method,
                reviewed_by=email,
                notes=payload.notes,
            )

        else:
            if not payload.notes or not payload.notes.strip():
                raise ValueError("A decision reason is required.")

            result = review_application(
                verification_id,
                payload.decision,
                email,
                notes=payload.notes,
                expected_submission_revision=(
                    payload.expected_submission_revision
                ),
            )

    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc

    background_tasks.add_task(
        notify_saved_decision,
        verification_id,
        payload.expected_submission_revision,
        payload.decision,
    )

    return result
