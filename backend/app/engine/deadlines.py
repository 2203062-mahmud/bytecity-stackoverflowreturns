"""Work that is due at a city time, even when no event arrives."""

import asyncio
import logging
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.db.models import Case, Freeze, Run, RunStatus
from app.engine.clock import CLOSING_WINDOW, RENEW_BEFORE, city_clock
from app.engine.handlers import Services
from app.engine.recover import take_late_answers
from app.engine.theft import continue_case

logger = logging.getLogger(__name__)


async def work_on_due_cases(services: Services, run_id: uuid.UUID) -> None:
    """Renew temporary freezes in time. At the end of the run, close every open case."""
    run = await _running(services, run_id)
    clock = city_clock(run) if run else None
    if clock is None or run.ends_at is None:
        return
    city_now = clock.now(datetime.now(UTC))
    closing = city_now >= run.ends_at - CLOSING_WINDOW
    if closing:
        case_ids = await _open_cases(services, run_id)
        if case_ids:  # An answer can wait in a long row of events. The outcome must count it.
            await take_late_answers(services, run_id, timedelta())
    else:
        freezes = await _temporary_freezes(services, run_id)
        case_ids = {f.case_id for f in freezes if city_now >= f.expires_at - RENEW_BEFORE}
    # All at once: a case can wait for a model, and the others can't wait for that.
    results = await asyncio.gather(
        *(continue_case(services, case_id, city_now, closing=closing) for case_id in case_ids),
        return_exceptions=True,
    )
    for case_id, result in zip(case_ids, results, strict=True):
        if isinstance(result, Exception):
            logger.error("Could not continue case %s", case_id, exc_info=result)


async def seconds_until_due(services: Services, run_id: uuid.UUID) -> float | None:
    """Real seconds until the next deadline, or None when none is ahead."""
    run = await _running(services, run_id)
    clock = city_clock(run) if run else None
    if clock is None or run.ends_at is None:
        return None
    now = datetime.now(UTC)
    if clock.now(now) >= run.ends_at - CLOSING_WINDOW:
        return run.seconds_per_minute  # Try again every city minute until all cases are closed.
    freezes = await _temporary_freezes(services, run_id)
    deadlines = [run.ends_at - CLOSING_WINDOW, *(f.expires_at - RENEW_BEFORE for f in freezes)]
    waits = [clock.real_seconds_until(deadline, now) for deadline in deadlines]
    return min((wait for wait in waits if wait > 0), default=None)


async def _running(services: Services, run_id: uuid.UUID) -> Run | None:
    async with services.sessions() as session:
        run = await session.get_one(Run, run_id)
    return run if run.status == RunStatus.RUNNING else None


async def _open_cases(services: Services, run_id: uuid.UUID) -> set[uuid.UUID]:
    async with services.sessions() as session:
        return set(
            await session.scalars(
                select(Case.id).where(Case.run_id == run_id, Case.state != "CLOSED")
            )
        )


async def _temporary_freezes(services: Services, run_id: uuid.UUID) -> list[Freeze]:
    async with services.sessions() as session:
        return list(
            await session.scalars(
                select(Freeze).where(
                    Freeze.run_id == run_id,
                    Freeze.kind == "TEMPORARY",
                    Freeze.status == "ACTIVE",
                    Freeze.expires_at.is_not(None),
                )
            )
        )
