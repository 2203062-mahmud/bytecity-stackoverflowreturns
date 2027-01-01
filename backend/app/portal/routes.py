"""All portal pages except sign-in. Each module holds one part of docs/api.md."""

from fastapi import APIRouter

from app.portal import admin, cases, corrections, documents, freezes, notices

router = APIRouter()
for part in (admin, cases, corrections, documents, freezes, notices):
    router.include_router(part.router)
