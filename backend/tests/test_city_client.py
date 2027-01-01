import asyncio

import httpx
import pytest

from app.city import client as client_module
from app.city.client import CityClient
from app.city.errors import CityError, OutcomeUnknownError
from app.city.rate_limit import Priority, RateLimiter


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch):
    monkeypatch.setattr(client_module, "RETRY_DELAYS", (0, 0))


def city_that_answers(*answers: httpx.Response | Exception) -> tuple[CityClient, list]:
    requests: list[httpx.Request] = []
    remaining = iter(answers)

    def answer(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        reply = next(remaining)
        if isinstance(reply, Exception):
            raise reply
        return reply

    transport = httpx.MockTransport(answer)
    return CityClient("http://city", "key", transport=transport), requests


def error(status: int, code: str) -> httpx.Response:
    return httpx.Response(status, json={"error": code, "message": "…"})


FREEZE = {"type": "REQUEST_FREEZE", "account_id": "DW-1", "amount": 50000}


async def start_freeze(city: CityClient) -> dict:
    return await city.start_action("R-1", "K-1", FREEZE, idempotency_key="key-1")


async def test_an_action_is_repeated_with_the_same_key_when_it_did_not_happen():
    accepted = httpx.Response(202, json={"action_id": "A-1"})
    city, requests = city_that_answers(
        error(503, "BANK_UNAVAILABLE"), error(429, "SLOW_DOWN"), accepted
    )
    assert await start_freeze(city) == {"action_id": "A-1"}
    assert [r.headers["Idempotency-Key"] for r in requests] == ["key-1"] * 3


@pytest.mark.parametrize("answer", [error(504, "BANK_TIMEOUT"), httpx.ReadTimeout("slow")])
async def test_an_action_that_may_have_worked_is_never_repeated(answer):
    city, requests = city_that_answers(answer)
    with pytest.raises(OutcomeUnknownError):
        await start_freeze(city)
    assert len(requests) == 1


async def test_reading_is_repeated_after_a_timeout():
    city, _ = city_that_answers(
        error(504, "BANK_TIMEOUT"), httpx.Response(200, json={"ref": "TX-1"})
    )
    assert await city.transfer("R-1", "TX-1") == {"ref": "TX-1"}


async def test_a_refusal_is_reported_at_once():
    city, requests = city_that_answers(error(404, "TRANSFER_NOT_FOUND"))
    with pytest.raises(CityError) as raised:
        await city.transfer("R-1", "TX-1")
    assert raised.value.code == "TRANSFER_NOT_FOUND"
    assert len(requests) == 1


async def test_all_pages_of_documents_are_read():
    city, requests = city_that_answers(
        httpx.Response(200, json={"documents": [{"id": "1"}, {"id": "2"}], "next": "/more"}),
        httpx.Response(200, json={"documents": [{"id": "3"}], "next": None}),
    )
    assert [d["id"] for d in await city.documents()] == ["1", "2", "3"]
    assert requests[1].url.params["offset"] == "2"


async def test_the_limiter_sends_urgent_requests_first_and_keeps_the_limit():
    limiter = RateLimiter(2, period=0.05)
    sent: list[tuple[str, float]] = []
    loop = asyncio.get_running_loop()

    async def send(name: str, priority: Priority) -> None:
        await limiter.acquire(priority)
        sent.append((name, loop.time()))

    await asyncio.gather(
        send("first", Priority.NORMAL),
        send("second", Priority.NORMAL),
        send("poll", Priority.BACKGROUND),
        send("lookup", Priority.NORMAL),
        send("freeze", Priority.FREEZE),
    )
    assert [name for name, _ in sent] == ["first", "second", "freeze", "lookup", "poll"]
    for (_, earlier), (_, later) in zip(sent, sent[2:], strict=False):
        assert later - earlier >= 0.045
