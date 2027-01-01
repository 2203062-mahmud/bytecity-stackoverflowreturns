"""Weighs the whole case, so that the review of each account sees how the theft played out."""

import uuid

from sqlalchemy import func, select

from app.city.errors import CityError
from app.db.models import Case, MoneyFlow, Timeline
from app.engine.handlers import Services
from app.engine.lookups import city_run_of, city_time, look_up_account, look_up_transfers
from app.engine.trail import stolen_transfers
from app.investigate.theft_picture import trail_signals, victim_signals
from app.llm.contract import Signal

NOTE = "THEFT_PICTURE"

# The victim's past doesn't change during a case. After a restart it is simply looked up again.
_victims: dict[uuid.UUID, list[Signal]] = {}


async def case_signals(services: Services, case: Case, flows: list[MoneyFlow]) -> list[Signal]:
    thefts = await stolen_transfers(services, case)
    if not thefts:
        return []
    signals = [*await _victim(services, case, thefts), *trail_signals(flows, thefts[0].at)]
    if signals:
        title = "How the theft looks: " + "; ".join(signal.detail for signal in signals)
        await note_if_changed(services, case, NOTE, title)
    return signals


async def _victim(services: Services, case: Case, thefts: list) -> list[Signal]:
    if case.id not in _victims:
        city_run = await city_run_of(services, case.run_id)
        victim = thefts[0].from_account
        try:
            account = await look_up_account(services, case.run_id, city_run, victim)
            transfers = await look_up_transfers(services, case.run_id, city_run, victim)
        except CityError:
            return []  # Asked again at the next step
        _victims[case.id] = victim_signals(account, transfers, thefts)
    return _victims[case.id]


async def note_if_changed(services: Services, case: Case, kind: str, title: str) -> None:
    """Add a line to the case's timeline, unless the last line of this kind says the same."""
    at = await city_time(services, case.run_id)
    async with services.sessions.begin() as session:
        latest = await session.scalar(
            select(Timeline.title)
            .where(Timeline.case_id == case.id, Timeline.type == kind)
            .order_by(Timeline.seq.desc())
            .limit(1)
        )
        if latest == title:
            return
        seq = await session.scalar(select(func.count()).where(Timeline.case_id == case.id))
        session.add(
            Timeline(
                run_id=case.run_id,
                case_id=case.id,
                seq=(seq or 0) + 1,
                at=at,
                type=kind,
                title=title,
                status="DONE",
            )
        )
