"""Works through stored events: once each, and in order within a case, with one worker per run."""

import asyncio
import logging
import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select

from app.city.errors import CityError, OutcomeUnknownError
from app.db.models import Case, Event, Run, RunStatus
from app.engine.clock import city_clock
from app.engine.deadlines import seconds_until_due, work_on_due_cases
from app.engine.events import store_missed_events
from app.engine.handlers import HANDLERS, Services, end_run
from app.engine.lanes import lanes_by_case
from app.engine.model_costs import working_on
from app.engine.recover import recover_run
from app.engine.theft import continue_case
from app.phones import mask_phones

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
        self._reading: set[asyncio.Task[None]] = set()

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
        reading = asyncio.create_task(self._services.read_ahead.start(run_id))
        self._reading.add(reading)  # Without a reference, the task could disappear.
        reading.add_done_callback(self._reading.discard)
        self._wake[run_id].set()

    def _start_worker(self, run_id: uuid.UUID, *, catch_up: bool) -> None:
        worker = self._workers.get(run_id)
        if worker is not None and not worker.done():
            return
        self._wake[run_id] = asyncio.Event()
        self._workers[run_id] = asyncio.create_task(self._work(run_id, catch_up=catch_up))

    async def _work(self, run_id: uuid.UUID, *, catch_up: bool) -> None:
        with working_on(run_id=run_id):
            await self._work_until_ended(run_id, catch_up=catch_up)

    async def _work_until_ended(self, run_id: uuid.UUID, *, catch_up: bool) -> None:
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
                await recover_run(self._services, run_id)
                await work_on_due_cases(self._services, run_id)
                async with self._services.sessions() as session:
                    if (await session.get_one(Run, run_id)).status == RunStatus.ENDED:
                        self._services.read_ahead.forget(run_id)
                        return
            except Exception:
                logger.exception("The worker of run %s failed and will continue", run_id)
                await asyncio.sleep(1)
            try:
                async with asyncio.timeout(await self._idle_seconds(run_id)):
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
            lanes = await lanes_by_case(self._services.sessions, event)
            await asyncio.gather(*(self._process_in_order(lane) for lane in lanes))
            # A freeze that ends soon can't wait until a long row of events is done.
            await work_on_due_cases(self._services, run_id)

    async def _idle_seconds(self, run_id: uuid.UUID) -> float:
        """Sleep no longer than the next deadline allows."""
        try:
            due = await seconds_until_due(self._services, run_id)
        except Exception:
            logger.exception("Run %s: could not read the next deadline", run_id)
            return IDLE_CHECK_SECONDS
        return IDLE_CHECK_SECONDS if due is None else min(due, IDLE_CHECK_SECONDS)

    async def _resume_cases(self, run_id: uuid.UUID) -> None:
        """After a restart, continue cases that were waiting on a result."""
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

    async def _process_in_order(self, events: list[Event]) -> None:
        for event in events:
            await self._process(event)

    async def _process(self, event: Event) -> None:
        """A failed event is recorded and never blocks the ones after it."""
        await self._correct_clock(event)
        handler = HANDLERS.get(event.kind)
        problem = None if handler else f"No handler for {event.kind}"
        recovery = None
        for attempt in range(1, ATTEMPTS + 1):
            if handler is None:
                break
            try:
                message_id = event.payload.get("id") if event.kind == "MESSAGE" else None
                with working_on(message_id=message_id):
                    await handler(self._services, event)
                recovery = f"Worked on attempt {attempt}" if problem else None
                break
            except Exception as error:
                problem = mask_phones(f"{type(error).__name__}: {error}")
                logger.exception("Event %s (%s), attempt %d failed", event.n, event.kind, attempt)
                if attempt < ATTEMPTS:
                    await asyncio.sleep(attempt)
        async with self._services.sessions.begin() as session:
            stored = await session.get_one(Event, event.id)
            stored.processed_real = datetime.now(UTC)
            stored.error = problem
            stored.recovery = recovery

    async def _correct_clock(self, event: Event) -> None:
        async with self._services.sessions.begin() as session:
            run = await session.get_one(Run, event.run_id, with_for_update=True)
            clock = city_clock(run)
            if clock is None:
                return
            corrected = clock.observe(event.at, event.received_real)
            run.clock_at, run.clock_real = corrected.at, corrected.real
