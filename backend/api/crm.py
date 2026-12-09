"""Authenticated family CRM API."""

import json
from contextlib import closing

from fastapi import APIRouter, HTTPException, Request, Response

from backend.api.auth import require_same_origin
from backend.api.registration import require_verified_email
from backend.crm.database import connect

router = APIRouter(prefix="/api/crm")


@router.get("")
def get_crm(request: Request, response: Response):
    response.headers["Cache-Control"] = "no-store"
    email = require_verified_email(request).strip().lower()

    if request.headers.get("X-CRM-Account") != email:
        raise HTTPException(
            status_code=409,
            detail="The signed-in account has changed.",
        )

    with closing(connect()) as db:
        row = db.execute(
            "SELECT records FROM family_crm WHERE email = ?",
            (email,),
        ).fetchone()

    return {
        "exists": row is not None,
        "records": json.loads(row[0]) if row else {},
    }


@router.put("")
def save_crm(records: dict, request: Request, response: Response):
    response.headers["Cache-Control"] = "no-store"
    require_same_origin(request)
    email = require_verified_email(request).strip().lower()

    if request.headers.get("X-CRM-Account") != email:
        raise HTTPException(
            status_code=409,
            detail="The signed-in account has changed.",
        )

    if any(
        not isinstance(entry, dict)
        for entry in records.values()
    ):
        raise HTTPException(
            status_code=422,
            detail="Invalid CRM records.",
        )

    try:
        payload = json.dumps(records, allow_nan=False)
    except (ValueError, TypeError) as exc:
        raise HTTPException(
            status_code=422,
            detail="Invalid CRM values.",
        ) from exc

    if len(payload.encode("utf-8")) > 1000000:
        raise HTTPException(
            status_code=413,
            detail="CRM records are too large.",
        )

    with closing(connect()) as db, db:
        db.execute("""
            INSERT INTO family_crm (email, records)
            VALUES (?, ?)
            ON CONFLICT(email) DO UPDATE SET
                records = excluded.records,
                updated_at = CURRENT_TIMESTAMP
        """, (email, payload))

    return {"saved": True}
