"""Serves the built front end, when there is one."""

from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException
from starlette.responses import Response
from starlette.types import Scope

from app.api.errors import ApiError

DIST = Path(__file__).resolve().parents[3] / "frontend" / "dist"
BACKEND_PATHS = {"api", "events", "healthz"}


class Frontend(StaticFiles):
    async def get_response(self, path: str, scope: Scope) -> Response:
        top = Path(path).parts[:1]
        if top and top[0] in BACKEND_PATHS:
            raise ApiError(404, "NOT_FOUND", "There is no such address.")
        try:
            response = await super().get_response(path, scope)
        except HTTPException as error:
            # A page such as /bank/cases is not a file: the front end's own router opens it.
            if error.status_code != 404 or top == ("assets",):
                raise
            response = await super().get_response("index.html", scope)
        # Names in assets/ change with their content. The rest must be checked after a deployment.
        fresh = "public, max-age=31536000, immutable" if top == ("assets",) else "no-cache"
        response.headers["Cache-Control"] = fresh
        return response


def add_frontend(app: FastAPI, dist: Path = DIST) -> None:
    """Add this last, because it answers every path that no route has taken."""
    if dist.is_dir():
        app.mount("/", Frontend(directory=dist, html=True))
