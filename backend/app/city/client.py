"""The only code that calls the Byte City API."""

import asyncio
from collections import defaultdict
from datetime import datetime
from typing import Any

import httpx

from app.city.errors import CityError, OutcomeUnknownError
from app.city.rate_limit import Priority, RateLimiter

type Json = dict[str, Any]

OUTSIDE_RUNS = ""
RETRY_DELAYS = (0.5, 1.0, 2.0, 4.0)


class CityClient:
    def __init__(
        self,
        base_url: str,
        key: str,
        *,
        requests_per_second: int = 8,
        timeout: float = 15.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._http = httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            headers={"Authorization": f"Bearer {key}"},
            timeout=timeout,
            transport=transport,
        )
        self._limiters: defaultdict[str, RateLimiter] = defaultdict(
            lambda: RateLimiter(requests_per_second)
        )

    async def close(self) -> None:
        await self._http.aclose()

    # Bank documents outside a run

    async def documents(self) -> list[Json]:
        return await self._all_documents(OUTSIDE_RUNS, "/v1/documents")

    async def document_file(self, document: str) -> bytes:
        response = await self._read(OUTSIDE_RUNS, f"/v1/documents/{document}/file")
        return response.content

    # Runs

    async def run(self, run: str) -> Json:
        return await self._read_json(run, "")

    async def inbox(self, run: str, after: int) -> list[Json]:
        body = await self._read_json(run, "/inbox", params={"after": after})
        return body["events"]

    async def run_documents(self, run: str) -> list[Json]:
        return await self._all_documents(run, f"/v1/runs/{run}/documents")

    async def connect_bank(self, run: str, bank: str, token: str) -> None:
        await self._write(run, f"/banks/{bank}/connect", {"token": token}, repeatable=True)

    async def file(self, run: str, file: str) -> bytes:
        response = await self._read(run, f"/v1/runs/{run}/files/{file}")
        return response.content

    # Bank records

    async def transfer(self, run: str, transfer: str) -> Json:
        return await self._read_json(run, f"/transfers/{transfer}")

    async def account(self, run: str, account: str) -> Json:
        return await self._read_json(run, f"/accounts/{account}")

    async def account_transfers(
        self,
        run: str,
        account: str,
        *,
        from_time: datetime | None = None,
        to_time: datetime | None = None,
        priority: Priority = Priority.NORMAL,
    ) -> list[Json]:
        params = {
            name: value.isoformat()
            for name, value in (("from", from_time), ("to", to_time))
            if value is not None
        }
        body = await self._read_json(
            run, f"/accounts/{account}/transfers", params=params, priority=priority
        )
        return body["transfers"]

    # Messages and cases

    async def reply(self, run: str, message: str, text: str) -> Json:
        return await self._write(run, f"/messages/{message}/reply", {"message": text})

    async def open_case(self, run: str, messages: list[str]) -> str:
        body = await self._write(run, "/cases", {"message_ids": messages})
        return body["case_id"]

    async def add_message(self, run: str, case: str, message: str) -> Json:
        return await self._write(run, f"/cases/{case}/messages", {"message_id": message})

    async def close_case(self, run: str, case: str, closing: Json) -> Json:
        return await self._write(run, f"/cases/{case}/close", closing)

    # Actions

    async def start_action(
        self,
        run: str,
        case: str,
        action: Json,
        *,
        idempotency_key: str,
        priority: Priority = Priority.NORMAL,
    ) -> Json:
        """Start an action once. The outbox decides what to do after an error."""
        return await self._write(
            run,
            f"/cases/{case}/actions",
            action,
            headers={"Idempotency-Key": idempotency_key},
            priority=priority,
        )

    async def action(self, run: str, action: str) -> Json:
        return await self._read_json(run, f"/actions/{action}")

    async def freeze(self, run: str, freeze: str) -> Json:
        return await self._read_json(run, f"/freezes/{freeze}")

    # Requests

    async def _all_documents(self, run: str, path: str) -> list[Json]:
        documents: list[Json] = []
        while True:
            params = {"limit": 50, "offset": len(documents)}
            page = (await self._read(run, path, params=params)).json()
            documents.extend(page["documents"])
            if page["next"] is None or not page["documents"]:
                return documents

    async def _read_json(
        self,
        run: str,
        path: str,
        *,
        params: Json | None = None,
        priority: Priority = Priority.NORMAL,
    ) -> Json:
        response = await self._read(run, f"/v1/runs/{run}{path}", params=params, priority=priority)
        return response.json()

    async def _read(
        self,
        run: str,
        path: str,
        *,
        params: Json | None = None,
        priority: Priority = Priority.NORMAL,
    ) -> httpx.Response:
        """Reading changes nothing, so it is always safe to repeat."""
        return await self._send("GET", run, path, params=params, priority=priority, repeatable=True)

    async def _write(
        self,
        run: str,
        path: str,
        body: Json,
        *,
        headers: dict[str, str] | None = None,
        priority: Priority = Priority.NORMAL,
        repeatable: bool = False,
    ) -> Json:
        response = await self._send(
            "POST",
            run,
            f"/v1/runs/{run}{path}",
            json=body,
            headers=headers,
            priority=priority,
            repeatable=repeatable,
        )
        return response.json() if response.content else {}

    async def _send(
        self,
        method: str,
        run: str,
        path: str,
        *,
        priority: Priority,
        repeatable: bool,
        **request: Any,
    ) -> httpx.Response:
        """Send a request, and repeat it only when that can't do the same thing twice.

        `429` and `503` mean it did not happen. After `504` or no answer it may have happened.
        """
        for delay in (*RETRY_DELAYS, None):
            await self._limiters[run].acquire(priority)
            error: Exception
            try:
                response = await self._http.request(method, path, **request)
            except httpx.ConnectError as failure:
                error, can_retry = CityError(0, "NO_CONNECTION", str(failure)), True
            except httpx.TransportError as failure:
                error, can_retry = OutcomeUnknownError(repr(failure)), repeatable
            else:
                if response.is_success:
                    return response
                error = _read_error(response)
                can_retry = response.status_code in (429, 503)
                if response.status_code == 504:
                    error, can_retry = OutcomeUnknownError(str(error)), repeatable
            if delay is None or not can_retry:
                raise error
            await asyncio.sleep(delay)
        raise AssertionError("unreachable")


def _read_error(response: httpx.Response) -> CityError:
    try:
        body = response.json()
    except ValueError:
        body = None
    if not isinstance(body, dict):
        body = {}
    return CityError(
        response.status_code,
        str(body.get("error", "UNKNOWN")),
        str(body.get("message", response.reason_phrase)),
        body,
    )
