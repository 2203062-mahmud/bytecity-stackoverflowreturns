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
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app),
            base_url="http://us",
            headers={"Origin": "http://us"},
        ) as client,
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


async def test_another_bank_cannot_open_a_case_by_id(api, database):
    import uuid
    from datetime import UTC, datetime

    from app.db.models import Case, Run

    run_id = uuid.uuid4()
    case_id = uuid.uuid4()
    async with database.sessions.begin() as session:
        session.add(Run(id=run_id, city_run_id="R-8", status="ENDED"))
        await session.flush()
        session.add(
            Case(
                id=case_id,
                run_id=run_id,
                city_case_id="K-8",
                kind="THEFT",
                state="CLOSED",
                outcome="RECOVERED",
                caller_bank="BCB",
                customer_id="C-1",
                customer_name="Caller",
                customer_accounts=["BC-1"],
                language="ENGLISH",
                summary="Secret story",
                opened_at=datetime.now(UTC),
            )
        )
    await api.post(
        "/api/auth/login",
        json={"email": "admin@goldenhour.example", "password": "admin-password"},
    )
    signup = await api.post(
        "/api/auth/signup",
        json={
            "name": "Neon Officer",
            "email": "neon-scope@example.com",
            "password": "long-enough-password",
            "bank": "NEON",
        },
    )
    await api.post(f"/api/admin/officers/{signup.json()['officer_id']}/approve")
    await api.post(
        "/api/auth/login",
        json={"email": "neon-scope@example.com", "password": "long-enough-password"},
    )
    for path in (
        f"/api/cases/{case_id}",
        f"/api/cases/{case_id}/timeline",
        f"/api/cases/{case_id}/money-map",
        f"/api/cases/{case_id}/links",
        f"/api/cases/{case_id}/corrections",
    ):
        hidden = await api.get(path)
        assert hidden.status_code == 404


async def test_an_invalid_case_id_is_missing_not_a_crash(api):
    await api.post(
        "/api/auth/login",
        json={"email": "admin@goldenhour.example", "password": "admin-password"},
    )
    missing = await api.get("/api/cases/not-a-uuid")
    assert missing.status_code == 404


async def test_a_notice_with_a_date_can_be_saved(api):
    await api.post(
        "/api/auth/login",
        json={"email": "admin@goldenhour.example", "password": "admin-password"},
    )
    signup = await api.post(
        "/api/auth/signup",
        json={
            "name": "Neon Officer",
            "email": "neon-notice@example.com",
            "password": "long-enough-password",
            "bank": "NEON",
        },
    )
    await api.post(f"/api/admin/officers/{signup.json()['officer_id']}/approve")
    await api.post(
        "/api/auth/login",
        json={"email": "neon-notice@example.com", "password": "long-enough-password"},
    )
    saved = await api.post(
        "/api/notices",
        json={
            "title": "Lobby",
            "body": "Open until noon",
            "starts_on": None,
            "ends_on": "2027-01-08",
        },
    )
    assert saved.status_code == 201
    assert saved.json()["ends_on"] == "2027-01-08"


async def test_a_changing_request_needs_the_same_origin(api):
    refused = await api.post(
        "/api/auth/login",
        json={"email": "admin@goldenhour.example", "password": "admin-password"},
        headers={"Origin": "http://elsewhere"},
    )
    assert refused.status_code == 403
    assert refused.json()["error"] == "FORBIDDEN"
