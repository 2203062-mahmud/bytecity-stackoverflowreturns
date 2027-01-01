"""Error answers, in the same shape as Byte City's."""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

logger = logging.getLogger(__name__)


class ApiError(Exception):
    def __init__(self, status: int, error: str, message: str, field: str | None = None) -> None:
        super().__init__(message)
        self.status = status
        self.body = {"error": error, "message": message}
        if field:
            self.body["field"] = field


def add_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def api_error(request: Request, error: ApiError) -> JSONResponse:
        return JSONResponse(error.body, error.status)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, error: RequestValidationError) -> JSONResponse:
        problem = error.errors()[0]
        field = ".".join(str(part) for part in problem["loc"][1:])
        if problem["type"] == "json_invalid":
            body = {"error": "INVALID_JSON", "message": "The body is not valid JSON."}
        elif problem["type"] == "missing":
            body = {"error": "MISSING_FIELD", "message": f"The field '{field}' is missing."}
        else:
            body = {"error": "INVALID_VALUE", "message": f"The field '{field}' is not valid."}
        return JSONResponse(body | ({"field": field} if field else {}), 400)

    @app.exception_handler(Exception)
    async def server_error(request: Request, error: Exception) -> JSONResponse:
        logger.error("%s %s failed", request.method, request.url.path, exc_info=error)
        return JSONResponse({"error": "SERVER_ERROR", "message": "Something went wrong."}, 500)
