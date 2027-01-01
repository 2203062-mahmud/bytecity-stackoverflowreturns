"""Stores incoming events. Each event is stored once, whatever Byte City sends again."""

import uuid
from datetime import UTC, datetime
from typing import Any

from pydantic import AwareDatetime, BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Event, Run, RunStatus
from app.db.session import Sessions
from app.rules.text import without_nul


class IncomingEvent(BaseModel):
    """The fields every event has. The rest stays in the payload."""

    run_id: str = Field(min_length=1)
    n: int = Field(ge=0)
    kind: str = Field(min_length=1)
    at: AwareDatetime


async def store_event(
    sessions: Sessions, event: IncomingEvent, payload: dict[str, Any]
) -> uuid.UUID:
    """Save an event from the event API and return our id for its run."""
    payload = _storable(payload)
    async with sessions.begin() as session:
        await _lock_city_run(session, event.run_id)
        run = await _latest_run(session, event.run_id)
        if run is not None:
            stored = await _stored_event(session, run.id, event.n)
            if stored is not None and stored.payload == payload:
                return run.id
            # A known number with other content, or anything new after the end, is a new run
            # that was given an old id.
            if stored is not None or run.status == RunStatus.ENDED:
                run = None
        if run is None:
            run = Run(id=uuid.uuid4(), city_run_id=event.run_id)
            session.add(run)
            await session.flush()
        session.add(_new_event(run.id, event, payload))
        return run.id


def _storable(value: Any) -> Any:
    """PostgreSQL can't store the character NUL, and a caller's text can contain it."""
    if isinstance(value, str):
        return without_nul(value)
    if isinstance(value, dict):
        return {name: _storable(item) for name, item in value.items()}
    return [_storable(item) for item in value] if isinstance(value, list) else value


async def store_missed_events(
    sessions: Sessions, run_id: uuid.UUID, payloads: list[dict[str, Any]]
) -> int:
    """Save events read from the inbox of a run we already know. Returns how many were new."""
    added = 0
    async with sessions.begin() as session:
        run = await session.get_one(Run, run_id)
        await _lock_city_run(session, run.city_run_id)
        for payload in map(_storable, payloads):
            event = IncomingEvent.model_validate(payload)
            if await _stored_event(session, run_id, event.n) is None:
                session.add(_new_event(run_id, event, payload))
                await session.flush()
                added += 1
    return added


def _new_event(run_id: uuid.UUID, event: IncomingEvent, payload: dict[str, Any]) -> Event:
    return Event(
        run_id=run_id,
        n=event.n,
        kind=event.kind,
        at=event.at,
        payload=payload,
        received_real=datetime.now(UTC),
    )


async def _lock_city_run(session: AsyncSession, city_run_id: str) -> None:
    """Two events of a new run can arrive together. Only one of them may create the run."""
    await session.execute(select(func.pg_advisory_xact_lock(func.hashtext(city_run_id))))


async def _latest_run(session: AsyncSession, city_run_id: str) -> Run | None:
    query = (
        select(Run).where(Run.city_run_id == city_run_id).order_by(Run.created_real.desc()).limit(1)
    )
    return await session.scalar(query)


async def _stored_event(session: AsyncSession, run_id: uuid.UUID, n: int) -> Event | None:
    return await session.scalar(select(Event).where(Event.run_id == run_id, Event.n == n))
