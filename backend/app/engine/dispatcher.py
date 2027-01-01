"""Works through stored events: in order, once each, with one worker per run."""

import asyncio
import logging
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select

from app.city.errors import CityError, OutcomeUnknownError
from app.db.models import Case, Event, Run, RunStatus
from app.engine.clock import city_clock
from app.engine.events import store_missed_events
from app.engine.handlers import HANDLERS, Services, end_run

logger = logging.getLogger(__name__)

# How long a missing event number may still be on its way before we ask the inbox for it.
GAP_GRACE_SECONDS = 0.5
# A safety net: look for missed events even if nothing arrives.
IDLE_CHECK_SECONDS = 20.0
ATTEMPTS = 3


class Dispatcher:
    def __init__(self, services: Services) -> None:
        self._services = services
        self._workers: dict[uuid.UUID, asyncio.Task[None]] = {}
        self._wake: dict[uuid.UUID, asyncio.Event] = {}

    async def start(self) -> None:
        """Continue every run that was active when the backend stopped."""
        async with self._services.sessions() as session:
            query = select(Run.id).where(Run.status != RunStatus.ENDED)
            run_ids = (await session.scalars(query)).all()
        for run_id in run_ids:
            self._start_worker(run_id, catch_up=True)

    async def stop(self) -> None:
        workers = list(self._workers.values())
        for worker in workers:
            worker.cancel()
        await asyncio.gather(*workers, return_exceptions=True)

    def notify(self, run_id: uuid.UUID) -> None:
        """Tell a run's worker that an event was stored."""
        self._start_worker(run_id, catch_up=False)
        self._wake[run_id].set()

    def _start_worker(self, run_id: uuid.UUID, *, catch_up: bool) -> None:
        worker = self._workers.get(run_id)
        if worker is not None and not worker.done():
            return
        self._wake[run_id] = asyncio.Event()
        self._workers[run_id] = asyncio.create_task(self._work(run_id, catch_up=catch_up))

    async def _work(self, run_id: uuid.UUID, *, catch_up: bool) -> None:
        wake = self._wake[run_id]
        resumed = False
        while True:
            try:
                if catch_up and not await self._catch_up(run_id):
                    return
                await self._process_stored(run_id)
                if not resumed:
                    await self._resume_cases(run_id)
                    resumed = True
                from app.engine.recover import recover_run

                await recover_run(self._services, run_id)
                await self._close_due_cases(run_id)
                async with self._services.sessions() as session:
                    if (await session.get_one(Run, run_id)).status == RunStatus.ENDED:
                        return
            except Exception:
                logger.exception("The worker of run %s failed and will continue", run_id)
                await asyncio.sleep(1)
            try:
                async with asyncio.timeout(await self._idle_timeout(run_id)):
                    await wake.wait()
                catch_up = False
            except TimeoutError:
                catch_up = True
            wake.clear()

    async def _process_stored(self, run_id: uuid.UUID) -> None:
        asked_for_gap = False
        while True:
            async with self._services.sessions() as session:
                query = (
                    select(Event)
                    .where(Event.run_id == run_id, Event.processed_real.is_(None))
                    .order_by(Event.n)
                    .limit(1)
                )
                event = await session.scalar(query)
                if event is None:
                    return
                earlier = await session.scalar(
                    select(func.count()).where(
                        Event.run_id == run_id, Event.n < event.n, Event.n > 0
                    )
                )
            if earlier < event.n - 1 and not asked_for_gap:
                asked_for_gap = True
                await asyncio.sleep(GAP_GRACE_SECONDS)
                await self._catch_up(run_id)
                continue
            asked_for_gap = False
            await self._process(event)

    async def _idle_timeout(self, run_id: uuid.UUID) -> float:
        """Wake in time for the closing window, even when a city minute is only a second."""
        async with self._services.sessions() as session:
            run = await session.get_one(Run, run_id)
        clock = city_clock(run)
        if run.status != RunStatus.RUNNING or clock is None or run.ends_at is None:
            return IDLE_CHECK_SECONDS
        now = datetime.now(UTC)
        window = run.ends_at - timedelta(minutes=5)
        city_now = clock.now(now)
        if city_now < window:
            until_window = clock.real_seconds_until(window, now)
            return min(IDLE_CHECK_SECONDS, max(until_window, 0.2))
        minute = run.seconds_per_minute or 1.0
        return min(IDLE_CHECK_SECONDS, max(minute, 0.5))

    async def _close_due_cases(self, run_id: uuid.UUID) -> None:
        """In the last 5 city minutes, close every case that is still open."""
        from app.engine.theft import continue_case

        async with self._services.sessions() as session:
            run = await session.get_one(Run, run_id)
            if run.status != RunStatus.RUNNING or run.ends_at is None:
                return
            clock = city_clock(run)
            if clock is None:
                return
            city_now = clock.now(datetime.now(UTC))
            if city_now < run.ends_at - timedelta(minutes=5):
                return
            case_ids = (
                await session.scalars(
                    select(Case.id).where(Case.run_id == run_id, Case.state != "CLOSED")
                )
            ).all()
        for case_id in case_ids:
            await continue_case(self._services, case_id, city_now, closing=True)

    async def _resume_cases(self, run_id: uuid.UUID) -> None:
        """After a restart, continue cases that were waiting on a result."""
        from app.engine.theft import continue_case

        async with self._services.sessions() as session:
            case_ids = (
                await session.scalars(
                    select(Case.id).where(Case.run_id == run_id, Case.state != "CLOSED")
                )
            ).all()
            run = await session.get_one(Run, run_id)
        if run.status != RunStatus.RUNNING:
            return
        for case_id in case_ids:
            await continue_case(
                self._services, case_id, run.clock_at or run.starts_at or datetime.now(UTC)
            )

    async def _catch_up(self, run_id: uuid.UUID) -> bool:
        """Fetch events we missed. Returns False if Byte City no longer has this run."""
        async with self._services.sessions() as session:
            run = await session.get_one(Run, run_id)
            numbers = (
                await session.scalars(
                    select(Event.n).where(Event.run_id == run_id, Event.n > 0).order_by(Event.n)
                )
            ).all()
        # The last number before the first gap.
        last = next((i for i, n in enumerate(numbers) if n != i + 1), len(numbers))
        try:
            missed = await self._services.city.inbox(run.city_run_id, last)
        except CityError as error:
            if error.code == "RUN_NOT_FOUND":
                await end_run(self._services.sessions, run_id)
                return False
            logger.warning("Run %s: could not read the inbox: %s", run.city_run_id, error)
            return True
        except OutcomeUnknownError as error:
            logger.warning("Run %s: could not read the inbox: %s", run.city_run_id, error)
            return True
        added = await store_missed_events(self._services.sessions, run_id, missed)
        if added:
            logger.info("Run %s: recovered %d missed events", run.city_run_id, added)
        return True

    async def _process(self, event: Event) -> None:
        """A failed event is recorded and never blocks the ones after it."""
        await self._correct_clock(event)
        handler = HANDLERS.get(event.kind)
        problem = None if handler else f"No handler for {event.kind}"
        for attempt in range(1, ATTEMPTS + 1):
            if handler is None:
                break
            try:
                await handler(self._services, event)
                problem = None
                break
            except Exception as error:
                problem = f"{type(error).__name__}: {error}"
                logger.exception("Event %s (%s), attempt %d failed", event.n, event.kind, attempt)
                if attempt < ATTEMPTS:
                    await asyncio.sleep(attempt)
        async with self._services.sessions.begin() as session:
            stored = await session.get_one(Event, event.id)
            stored.processed_real = datetime.now(UTC)
            stored.error = problem

    async def _correct_clock(self, event: Event) -> None:
        async with self._services.sessions.begin() as session:
            run = await session.get_one(Run, event.run_id, with_for_update=True)
            clock = city_clock(run)
            if clock is None:
                return
            corrected = clock.observe(event.at, event.received_real)
            run.clock_at, run.clock_real = corrected.at, corrected.real
