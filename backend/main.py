"""Supervised Visitation Directory API."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from backend.registration.database import (
    initialize as initialize_registration_database,
)
from backend.api.auth import router as auth_router
from backend.api.registration import router as registration_router
from backend.api.verification import router as verification_router
from backend.api.verification_documents import router as verification_documents_router
from backend.api.states import router as states_router
from backend.api.counties import router as counties_router
from backend.api.supervisors import router as supervisors_router

@asynccontextmanager
async def lifespan(_app):
    initialize_registration_database()
    yield


app = FastAPI(
    title="Supervised Visitation Directory",
    version="0.1.0",
    lifespan=lifespan,
)

app.include_router(supervisors_router)
app.include_router(auth_router)
app.include_router(registration_router)
app.include_router(verification_router)
app.include_router(verification_documents_router)
app.include_router(states_router)
app.include_router(counties_router)


@app.get("/api/health")
def health():
    return {"status": "ok"}
