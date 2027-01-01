"""The path from an incoming event to a connected, running run."""

import asyncio
from collections.abc import AsyncIterator

import httpx
import pytest
from sqlalchemy import func, select

from app.city.client import CityClient
from app.config import Settings
from app.db.models import Event, Run, RunBank, RunStatus
from app.db.session import Database
from app.main import create_app

AT = "2027-01-01T23:10:00+06:00"
HEADERS = {"Authorization": "Bearer city-key"}


def joined(n: int, bank: str, token: str) -> dict:
    return {
        "run_id": "R-1", "n": n, "kind": "BANK_JOINED", "at": AT,
        "bank": bank, "name": bank.title(), "token": token,
    }  # fmt: skip


STARTED = {
    "run_id": "R-1", "n": 3, "kind": "RUN_STARTED", "at": AT,
    "starts_at": AT, "ends_at": "2027-01-02T00:25:00+06:00", "seconds_per_minute": 9,
}  # fmt: skip
RUN = [joined(1, "BCB", "token-1"), joined(2, "NEON", "token-2"), STARTED]


class FakeCity:
    def __init__(self) -> None:
        self.events: list[dict] = []
        self.connected: list[str] = []

    def answer(self, request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/inbox"):
            after = int(request.url.params["after"])
            return httpx.Response(200, json={"events": [e for e in self.events if e["n"] > after]})
        if request.url.path.endswith("/connect"):
            self.connected.append(request.url.path.split("/")[-2])
            return httpx.Response(200, json={})
        if request.url.path.endswith("/documents"):
            return httpx.Response(
                200, json={"documents": [], "total": 0, "limit": 50, "offset": 0, "next": None}
            )
        return httpx.Response(404, json={"error": "PATH_NOT_FOUND", "message": "…"})

    def client(self) -> CityClient:
        return CityClient("http://city", "city-key", transport=httpx.MockTransport(self.answer))


@pytest.fixture
def fake_city() -> FakeCity:
    return FakeCity()


@pytest.fixture
def settings(database: Database) -> Settings:
    url = database.engine.url.render_as_string(hide_password=False)
    return Settings(
        city_url="http://city",
        city_key="city-key",
        database_url=url.replace("postgresql+asyncpg", "postgresql"),
        llm_api_key="",  # Tests never pay for a model.
    )


@pytest.fixture
async def api(settings: Settings, fake_city: FakeCity) -> AsyncIterator[httpx.AsyncClient]:
    app = create_app(settings, fake_city.client())
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url="http://us") as client,
    ):
        yield client


async def send(api: httpx.AsyncClient, *events: dict) -> None:
    for event in events:
        response = await api.post("/events", json=event, headers=HEADERS)
        assert (response.status_code, response.json()) == (200, {"ok": True})


async def wait_for_processed(database: Database, count: int) -> None:
    async with asyncio.timeout(5):
        while True:
            async with database.sessions() as session:
                query = select(func.count()).where(Event.processed_real.is_not(None))
                if await session.scalar(query) >= count:
                    return
            await asyncio.sleep(0.02)


async def test_a_run_connects_every_bank_and_starts(api, database, fake_city):
    await send(api, *RUN)
    await wait_for_processed(database, 3)
    assert fake_city.connected == ["BCB", "NEON"]
    async with database.sessions() as session:
        run = (await session.scalars(select(Run))).one()
        banks = (await session.scalars(select(RunBank))).all()
    assert run.status == RunStatus.RUNNING
    assert run.seconds_per_minute == 9
    assert all(bank.connected for bank in banks)


async def test_a_repeated_event_is_stored_and_handled_once(api, database, fake_city):
    await send(api, RUN[0], RUN[0], RUN[0])
    await wait_for_processed(database, 1)
    async with database.sessions() as session:
        assert await session.scalar(select(func.count()).select_from(Event)) == 1
    assert fake_city.connected == ["BCB"]


async def test_an_old_run_id_with_new_tokens_is_a_new_run(api, database):
    await send(api, *RUN)
    await send(api, joined(1, "BCB", "token-9"), joined(2, "NEON", "token-8"))
    await wait_for_processed(database, 5)
    async with database.sessions() as session:
        assert await session.scalar(select(func.count()).select_from(Run)) == 2


async def test_a_missing_event_is_read_from_the_inbox(api, database, fake_city):
    fake_city.events = RUN
    await send(api, RUN[0], RUN[2])
    await wait_for_processed(database, 3)
    assert fake_city.connected == ["BCB", "NEON"]


async def test_a_restart_continues_the_run(settings, database, fake_city):
    fake_city.events = RUN
    for events in ([RUN[0]], []):
        app = create_app(settings, fake_city.client())
        async with (
            app.router.lifespan_context(app),
            httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url="http://us") as client,
        ):
            await send(client, *events)
            await wait_for_processed(database, 1 if events else 3)
    async with database.sessions() as session:
        assert (await session.scalars(select(Run))).one().status == RunStatus.RUNNING


async def test_an_unknown_event_is_stored_and_marked(api, database):
    await send(api, {"run_id": "R-1", "n": 1, "kind": "SOMETHING_NEW", "at": AT})
    await wait_for_processed(database, 1)
    async with database.sessions() as session:
        assert "SOMETHING_NEW" in (await session.scalars(select(Event))).one().error


async def test_the_connection_check_is_answered_and_not_stored(api, database):
    await send(api, {"run_id": "R-0", "n": 0, "kind": "CONNECTION_CHECK", "at": AT})
    async with database.sessions() as session:
        assert await session.scalar(select(func.count()).select_from(Event)) == 0


async def test_wrong_requests_are_refused(api):
    assert (await api.post("/events", json=RUN[0])).json()["error"] == "WRONG_KEY"
    wrong = {"Authorization": "Bearer other"}
    assert (await api.post("/events", json=RUN[0], headers=wrong)).status_code == 401
    not_json = await api.post("/events", content="{", headers=HEADERS)
    assert (not_json.status_code, not_json.json()["error"]) == (400, "INVALID_JSON")
    missing = await api.post("/events", json={"run_id": "R-1"}, headers=HEADERS)
    assert (missing.status_code, missing.json()["error"]) == (400, "MISSING_FIELD")


async def test_health(api):
    assert (await api.get("/healthz")).json() == {"status": "ok", "database": "ok"}
