"""The event API. It checks the key, saves the event and answers. The work starts afterwards."""

import hmac
from typing import Any

from fastapi import APIRouter, Request
from pydantic import ValidationError

from app.api.errors import ApiError
from app.engine.events import IncomingEvent, store_event

router = APIRouter()


@router.post("/events")
async def receive_event(request: Request) -> dict[str, bool]:
    _check_key(request)
    payload = await _read_body(request)
    try:
        event = IncomingEvent.model_validate(payload)
    except ValidationError as error:
        problem = error.errors()[0]
        field = str(problem["loc"][0])
        code = "MISSING_FIELD" if problem["type"] == "missing" else "INVALID_VALUE"
        raise ApiError(400, code, f"The field '{field}' is missing or not valid.", field) from None
    if event.kind != "CONNECTION_CHECK":
        run_id = await store_event(request.app.state.database.sessions, event, payload)
        request.app.state.dispatcher.notify(run_id)
    return {"ok": True}


def _check_key(request: Request) -> None:
    expected = f"Bearer {request.app.state.settings.city_key.get_secret_value()}"
    received = request.headers.get("Authorization", "")
    if not hmac.compare_digest(received.encode(), expected.encode()):
        raise ApiError(401, "WRONG_KEY", "This key is missing or wrong.")


async def _read_body(request: Request) -> dict[str, Any]:
    try:
        payload = await request.json()
    except ValueError:
        payload = None
    if not isinstance(payload, dict):
        raise ApiError(400, "INVALID_JSON", "The body must be a JSON object.")
    return payload
