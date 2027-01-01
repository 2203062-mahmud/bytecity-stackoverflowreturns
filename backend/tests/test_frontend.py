"""The backend serves the front end without hiding its own addresses."""

import httpx
import pytest
from fastapi import FastAPI

from app.api.errors import add_error_handlers
from app.api.frontend import add_frontend


@pytest.fixture
async def browser(tmp_path):
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("the page")
    (tmp_path / "assets" / "main.js").write_text("the script")
    app = FastAPI()
    add_error_handlers(app)
    add_frontend(app, tmp_path)
    transport = httpx.ASGITransport(app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


@pytest.mark.parametrize("path", ["/", "/bank/cases/123"])
async def test_every_page_opens_the_front_end(browser, path):
    response = await browser.get(path)
    assert (response.status_code, response.text) == (200, "the page")
    assert response.headers["Cache-Control"] == "no-cache"


async def test_assets_are_files(browser):
    assert (await browser.get("/assets/main.js")).text == "the script"
    assert (await browser.get("/assets/old.js")).status_code == 404


@pytest.mark.parametrize("path", ["/api/unknown", "/events", "/healthz/unknown"])
async def test_backend_addresses_never_return_the_page(browser, path):
    response = await browser.get(path)
    assert (response.status_code, response.json()["error"]) == (404, "NOT_FOUND")
