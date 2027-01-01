"""What each kind of event does. Handlers run one at a time, in order, within a run."""

import logging
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.dialects.postgresql import insert

from app.city.client import CityClient
from app.db.models import Event, Run, RunBank, RunStatus
from app.db.session import Sessions

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Services:
    """What the handlers work with."""

    sessions: Sessions
    city: CityClient


type Handler = Callable[[Services, Event], Awaitable[None]]


async def bank_joined(services: Services, event: Event) -> None:
    """Accept the bank's offer. The clock can't start until every bank is connected."""
    bank, token = event.payload["bank"], event.payload["token"]
    async with services.sessions.begin() as session:
        run = await session.get_one(Run, event.run_id)
        values = {"name": event.payload["name"], "token": token}
        await session.execute(
            insert(RunBank)
            .values(run_id=run.id, bank=bank, connected=False, **values)
            .on_conflict_do_update(index_elements=["run_id", "bank"], set_=values)
        )
    await services.city.connect_bank(run.city_run_id, bank, token)
    async with services.sessions.begin() as session:
        row = await session.get_one(RunBank, (event.run_id, bank))
        row.connected = True
    logger.info("Run %s: connected %s", run.city_run_id, bank)


async def run_started(services: Services, event: Event) -> None:
    async with services.sessions.begin() as session:
        run = await session.get_one(Run, event.run_id, with_for_update=True)
        run.status = RunStatus.RUNNING
        run.starts_at = datetime.fromisoformat(event.payload["starts_at"])
        run.ends_at = datetime.fromisoformat(event.payload["ends_at"])
        run.seconds_per_minute = event.payload["seconds_per_minute"]
        run.clock_at = event.at
        run.clock_real = event.received_real
    logger.info("Run %s: started, ends at %s", run.city_run_id, run.ends_at)


async def run_ended(services: Services, event: Event) -> None:
    await end_run(services.sessions, event.run_id)


async def end_run(sessions: Sessions, run_id: uuid.UUID) -> None:
    async with sessions.begin() as session:
        run = await session.get_one(Run, run_id, with_for_update=True)
        run.status = RunStatus.ENDED
    logger.info("Run %s: ended", run.city_run_id)


HANDLERS: dict[str, Handler] = {
    "BANK_JOINED": bank_joined,
    "RUN_STARTED": run_started,
    "RUN_ENDED": run_ended,
}
