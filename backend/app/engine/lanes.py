"""Sorts waiting events by case, so that one case's slow model never holds up another case."""

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Action, CaseMessage, Event, Freeze, MoneyFlow
from app.db.session import Sessions

# These belong to cases that exist already. Every other kind can change all cases, so it is
# handled alone.
ABOUT_A_CASE = {"ACTION_RESULT", "CALLER_UPDATE", "TRANSFER_SEEN", "FREEZE_LAPSED"}
# Deadlines are checked after each round, so a round must stay short.
MOST_AT_ONCE = 12


async def lanes_by_case(sessions: Sessions, first: Event) -> list[list[Event]]:
    """`first` and the events right after it. Each lane is in order, and holds one case."""
    lanes: dict[uuid.UUID | None, list[Event]] = {}
    async with sessions() as session:
        for event in await _waiting_from(session, first):
            cases = await _cases_of(session, event) if event.kind in ABOUT_A_CASE else None
            if cases is None or len(cases) > 1:
                return list(lanes.values()) or [[first]]
            lanes.setdefault(next(iter(cases), None), []).append(event)
    return list(lanes.values())


async def _waiting_from(session: AsyncSession, first: Event) -> list[Event]:
    """Without a gap: a missing event may belong to one of the same cases."""
    rows = await session.scalars(
        select(Event)
        .where(Event.run_id == first.run_id, Event.n >= first.n, Event.processed_real.is_(None))
        .order_by(Event.n)
        .limit(MOST_AT_ONCE)
    )
    return [event for place, event in enumerate(rows) if event.n == first.n + place]


async def _cases_of(session: AsyncSession, event: Event) -> set[uuid.UUID]:
    about = event.payload
    if event.kind == "ACTION_RESULT":
        query = select(Action.case_id).where(
            Action.run_id == event.run_id, Action.city_action_id == about["action_id"]
        )
    elif event.kind == "CALLER_UPDATE":
        query = select(CaseMessage.case_id).where(
            CaseMessage.run_id == event.run_id, CaseMessage.message_id == about["message_id"]
        )
    elif event.kind == "FREEZE_LAPSED":
        query = select(Freeze.case_id).where(
            Freeze.run_id == event.run_id, Freeze.city_freeze_id == about["freeze_id"]
        )
    else:
        query = select(MoneyFlow.case_id).where(
            MoneyFlow.run_id == event.run_id, MoneyFlow.account_id == about["account_id"]
        )
    return set(await session.scalars(query))
