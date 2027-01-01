"""Opens the portal on the database of a test, after its run."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from sqlalchemy import update

from app.config import Settings
from app.db.models import Run, RunStatus
from app.db.session import Database
from app.main import create_app
from app.portal.guard import _login_attempts
from tests.test_events import FakeCity

PASSWORD = "long-enough-password"


class Portal:
    def __init__(self, client: httpx.AsyncClient) -> None:
        self.client = client

    async def sign_in(self, who: str) -> None:
        """`who` is `ADMIN` or a bank, whose officer is approved first."""
        await self._login("admin@x.example")
        if who == "ADMIN":
            return
        email = f"{who.lower()}@x.example"
        account = {"name": who, "email": email, "password": PASSWORD, "bank": who}
        signup = await self.client.post("/api/auth/signup", json=account)
        if signup.status_code == 201:
            officer = signup.json()["officer_id"]
            await self.client.post(f"/api/admin/officers/{officer}/approve")
        await self._login(email)

    async def _login(self, email: str) -> None:
        _login_attempts.clear()
        login = {"email": email, "password": PASSWORD}
        assert (await self.client.post("/api/auth/login", json=login)).status_code == 200

    async def read(self, path: str) -> dict:
        response = await self.client.get(f"/api{path}")
        assert response.status_code == 200, response.text
        return response.json()


@asynccontextmanager
async def open_portal(database: Database) -> AsyncIterator[Portal]:
    async with database.sessions.begin() as session:  # Its worker must not continue the run.
        await session.execute(update(Run).values(status=RunStatus.ENDED))
    url = database.engine.url.render_as_string(hide_password=False)
    settings = Settings(
        _env_file=None, city_url="http://city", city_key="city-key", session_secret="s",
        database_url=url.replace("postgresql+asyncpg", "postgresql"),
        admin_email="admin@x.example", admin_password=PASSWORD,
    )  # fmt: skip
    app = create_app(settings, FakeCity().client())
    transport = httpx.ASGITransport(app, raise_app_exceptions=False)
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=transport, base_url="http://us", headers={"Origin": "http://us"}
        ) as client,
    ):
        yield Portal(client)
    async with database.sessions.begin() as session:
        await session.execute(update(Run).values(status=RunStatus.RUNNING))
