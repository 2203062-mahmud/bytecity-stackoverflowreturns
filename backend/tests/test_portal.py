from collections.abc import AsyncIterator

import httpx
import pytest

from app.config import Settings
from app.db.session import Database
from app.main import create_app
from tests.test_events import FakeCity


@pytest.fixture
def settings(database: Database) -> Settings:
    url = database.engine.url.render_as_string(hide_password=False)
    return Settings(
        city_url="http://city",
        city_key="city-key",
        database_url=url.replace("postgresql+asyncpg", "postgresql"),
        session_secret="test-secret",
        admin_email="admin@goldenhour.example",
        admin_password="admin-password",
    )


@pytest.fixture
async def api(settings: Settings) -> AsyncIterator[httpx.AsyncClient]:
    app = create_app(settings, FakeCity().client())
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url="http://us") as client,
    ):
        yield client


async def test_admin_can_sign_in_and_see_banks(api):
    login = await api.post(
        "/api/auth/login",
        json={"email": "admin@goldenhour.example", "password": "admin-password"},
    )
    assert login.status_code == 200
    assert login.json()["role"] == "ADMIN"
    banks = await api.get("/api/admin/banks")
    assert banks.status_code == 200
    assert {item["bank"] for item in banks.json()["items"]} == {"BCB", "DOEL", "NEON", "OHB", "SKY"}


async def test_pending_officer_cannot_read_cases(api):
    signup = await api.post(
        "/api/auth/signup",
        json={
            "name": "Nadia Islam",
            "email": "nadia@neon.example",
            "password": "long-enough-password",
            "bank": "NEON",
        },
    )
    assert signup.status_code == 201
    await api.post(
        "/api/auth/login",
        json={"email": "nadia@neon.example", "password": "long-enough-password"},
    )
    refused = await api.get("/api/cases")
    assert refused.status_code == 403
    assert refused.json()["error"] == "NOT_APPROVED"


async def test_overview_before_a_run_is_missing(api):
    await api.post(
        "/api/auth/login",
        json={"email": "admin@goldenhour.example", "password": "admin-password"},
    )
    missing = await api.get("/api/admin/overview")
    assert missing.status_code == 404
