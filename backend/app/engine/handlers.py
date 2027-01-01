"""What each kind of event does. Handlers run one at a time, in order, within a case."""

import logging
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime
from functools import cached_property

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.city.client import CityClient
from app.db.models import Document, Event, Run, RunBank, RunStatus
from app.db.session import Sessions
from app.engine.read_ahead import ReadAhead
from app.llm.contract import LLMService

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Services:
    """What the handlers work with."""

    sessions: Sessions
    city: CityClient
    llm: LLMService

    @cached_property
    def read_ahead(self) -> ReadAhead:
        return ReadAhead(self.sessions, self.llm)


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
    await _read_rules_before_the_clock_starts(services, run)
    await services.city.connect_bank(run.city_run_id, bank, token)
    async with services.sessions.begin() as session:
        row = await session.get_one(RunBank, (event.run_id, bank))
        row.connected = True
    logger.info("Run %s: connected %s", run.city_run_id, bank)


async def _read_rules_before_the_clock_starts(services: Services, run: Run) -> None:
    """Reading all documents takes a while the first time. Until we connect, the night waits."""
    async with services.sessions() as session:
        known = await session.scalar(select(Document.id).where(Document.run_id == run.id).limit(1))
    if known is None:
        await _read_rules(services, run)


async def _read_rules(services: Services, run: Run) -> None:
    from app.rules.load import load_run_documents

    try:
        await load_run_documents(services, run.id, run.city_run_id)
    except Exception:
        logger.exception("Run %s: could not load the rule documents", run.city_run_id)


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
    await _read_rules(services, run)


async def message(services: Services, event: Event) -> None:
    from app.engine.reports import handle_message

    await handle_message(services, event)


async def action_result(services: Services, event: Event) -> None:
    from app.engine.reports import handle_action_result

    await handle_action_result(services, event)


async def caller_update(services: Services, event: Event) -> None:
    from app.engine.reports import handle_caller_update

    await handle_caller_update(services, event)


async def transfer_seen(services: Services, event: Event) -> None:
    from app.engine.reports import handle_transfer_seen

    await handle_transfer_seen(services, event)


async def freeze_lapsed(services: Services, event: Event) -> None:
    from app.engine.reports import handle_freeze_lapsed

    await handle_freeze_lapsed(services, event)


async def rule_change(services: Services, event: Event) -> None:
    from app.engine.rule_change import handle_rule_change

    await handle_rule_change(services, event)


async def run_ended(services: Services, event: Event) -> None:
    from app.db.models import Case
    from app.engine.theft import continue_case

    async with services.sessions() as session:
        case_ids = (
            await session.scalars(
                select(Case.id).where(Case.run_id == event.run_id, Case.state != "CLOSED")
            )
        ).all()
    for case_id in case_ids:
        try:
            await continue_case(services, case_id, event.at, closing=True)
        except Exception:
            logger.exception("Could not finish case %s", case_id)
    await end_run(services.sessions, event.run_id)


async def end_run(sessions: Sessions, run_id: uuid.UUID) -> None:
    async with sessions.begin() as session:
        run = await session.get_one(Run, run_id, with_for_update=True)
        run.status = RunStatus.ENDED
    logger.info("Run %s: ended", run.city_run_id)


HANDLERS: dict[str, Handler] = {
    "BANK_JOINED": bank_joined,
    "RUN_STARTED": run_started,
    "MESSAGE": message,
    "ACTION_RESULT": action_result,
    "CALLER_UPDATE": caller_update,
    "TRANSFER_SEEN": transfer_seen,
    "FREEZE_LAPSED": freeze_lapsed,
    "RULE_CHANGE": rule_change,
    "RUN_ENDED": run_ended,
}
