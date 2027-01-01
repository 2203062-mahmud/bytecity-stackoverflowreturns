"""Builds the application."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request

from app.api import events, health
from app.api.errors import add_error_handlers
from app.api.frontend import add_frontend
from app.city.client import CityClient
from app.config import Settings, get_settings
from app.db.session import Database
from app.engine.dispatcher import Dispatcher
from app.engine.handlers import Services
from app.engine.llm_log import RecordingLLM
from app.llm import create_llm_service
from app.portal import auth, routes
from app.portal.auth import ensure_admin
from app.portal.guard import check_origin


def create_app(settings: Settings | None = None, city: CityClient | None = None) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        database = Database(settings.async_database_url)
        client = city or CityClient(
            settings.city_url,
            settings.city_key.get_secret_value(),
            requests_per_second=settings.city_requests_per_second,
            timeout=settings.city_timeout_seconds,
        )
        llm = RecordingLLM(create_llm_service(settings), database.sessions)
        dispatcher = Dispatcher(Services(database.sessions, client, llm))
        app.state.settings = settings
        app.state.database = database
        app.state.city = client
        app.state.dispatcher = dispatcher
        await ensure_admin(
            database.sessions,
            settings.admin_email,
            settings.admin_password.get_secret_value(),
        )
        await dispatcher.start()
        yield
        await dispatcher.stop()
        await llm.close()
        await client.close()
        await database.close()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    app = FastAPI(title="Golden Hour", lifespan=lifespan)
    add_error_handlers(app)

    @app.middleware("http")
    async def origin_guard(request: Request, call_next):
        try:
            check_origin(request)
        except Exception as error:
            from fastapi.responses import JSONResponse

            from app.api.errors import ApiError

            if isinstance(error, ApiError):
                return JSONResponse(error.body, error.status)
            raise
        return await call_next(request)

    app.include_router(events.router)
    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(routes.router)
    add_frontend(app)
    return app
