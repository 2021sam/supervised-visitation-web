"""Supervised Visitation Directory API."""

from contextlib import asynccontextmanager

from backend.administration.database import (
    initialize as initialize_admin_database,
)

from fastapi import FastAPI
from backend.legal.documents import router as legal_router
from backend.settings.api import router as business_settings_router
from backend.settings.api import public_router as public_settings_router
from backend.registration.database import (
    initialize as initialize_registration_database,
)
from backend.api.inquiry import router as inquiry_router
from backend.api.intake import router as intake_router
from backend.api.crm import router as crm_router
from backend.crm.database import initialize as initialize_crm_database
from backend.inquiry.database import initialize as initialize_inquiry_database
from backend.intake.database import initialize as initialize_intake_database
from backend.api.auth import router as auth_router
from backend.auth.database import initialize as initialize_auth_database
from backend.api.administration import router as administration_router
from backend.api.administrator_documents import router as administrator_documents_router
from backend.api.administrator_verification import router as administrator_verification_router
from backend.api.administrator_decisions import router as administrator_decisions_router
from backend.api.administrator_court import router as administrator_court_router
from backend.api.administrator_signin import router as administrator_signin_router
from backend.api.registration import router as registration_router
from backend.api.verification import router as verification_router
from backend.api.verification_documents import router as verification_documents_router
from backend.api.states import router as states_router
from backend.api.counties import router as counties_router
from backend.api.supervisors import router as supervisors_router

@asynccontextmanager
async def lifespan(_app):
    initialize_admin_database()
    initialize_registration_database()
    initialize_auth_database()
    initialize_inquiry_database()
    initialize_intake_database()
    initialize_crm_database()
    yield


app = FastAPI(
    title="Supervised Visitation Directory",
    version="0.1.0",
    lifespan=lifespan,
)

app.include_router(supervisors_router)
app.include_router(legal_router)
app.include_router(auth_router)
app.include_router(inquiry_router)
app.include_router(intake_router)
app.include_router(crm_router)
app.include_router(administration_router)
app.include_router(business_settings_router)
app.include_router(public_settings_router)
app.include_router(administrator_documents_router)
app.include_router(administrator_verification_router)
app.include_router(administrator_decisions_router)
app.include_router(administrator_court_router)
app.include_router(administrator_signin_router)
app.include_router(registration_router)
app.include_router(verification_router)
app.include_router(verification_documents_router)
app.include_router(states_router)
app.include_router(counties_router)


@app.get("/api/health")
def health():
    return {"status": "ok"}
