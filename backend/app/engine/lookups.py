"""Reads the city's records, and keeps what we saw."""

import uuid
from datetime import UTC, datetime

from app.city.errors import CityError
from app.db.models import Run, SeenAccount, SeenTransfer
from app.engine.clock import city_clock
from app.engine.handlers import Services


async def look_up_transfer(services, run_id, city_run, ref) -> dict | None:
    try:
        record = await services.city.transfer(city_run, ref)
    except CityError as error:
        if error.code == "TRANSFER_NOT_FOUND":
            return None
        raise
    async with services.sessions.begin() as session:
        await session.merge(
            SeenTransfer(
                run_id=run_id,
                ref=record["ref"],
                at=datetime.fromisoformat(record["at"]),
                amount=record["amount"],
                from_account=record["from_account"],
                from_bank=record["from_bank"],
                to_account=record["to_account"],
                to_bank=record["to_bank"],
                memo=record.get("memo") or "",
                seen_at=datetime.now(UTC),
            )
        )
    return record


async def look_up_account(services, run_id, city_run, account_id) -> dict:
    record = await services.city.account(city_run, account_id)
    async with services.sessions.begin() as session:
        await session.merge(
            SeenAccount(
                run_id=run_id,
                account_id=account_id,
                bank=record["bank"],
                view=record["view"],
                looked_up_at=datetime.now(UTC),
                record=record,
            )
        )
    return record


async def look_up_transfers(services, run_id, city_run, account_id) -> list[dict]:
    return await services.city.account_transfers(city_run, account_id)


async def city_run_of(services, run_id) -> str:
    async with services.sessions() as session:
        return (await session.get_one(Run, run_id)).city_run_id


async def city_time(services: Services, run_id: uuid.UUID) -> datetime:
    """The city's time now. Everything in our records uses it."""
    async with services.sessions() as session:
        clock = city_clock(await session.get_one(Run, run_id))
    now = datetime.now(UTC)
    return clock.now(now) if clock else now
