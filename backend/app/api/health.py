"""Tells the host whether the service can work."""

import asyncio
import logging

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/healthz")
async def health(request: Request) -> JSONResponse:
    try:
        async with asyncio.timeout(3):
            await request.app.state.database.ping()
    except Exception:
        logger.exception("The database can't be reached")
        return JSONResponse({"status": "error", "database": "unreachable"}, 503)
    return JSONResponse({"status": "ok", "database": "ok"})
