"""Temporary freezes that run out, and cases that are still open when the run ends."""

from datetime import timedelta

import pytest
from sqlalchemy import select

from app.db.models import Freeze, Run
from app.engine.deadlines import seconds_until_due, work_on_due_cases
from app.engine.theft import continue_case
from tests.city import NOW, World, rule

ACCEPTED = {"status": "ACCEPTED", "freeze_id": "FZ-1", "kind": "TEMPORARY"}
LATER = {"status": "LATER"}


@pytest.fixture
async def world(database):
    """50,000 Tk sits at Neon under a temporary freeze. The police report is on its way."""
    world = World(database)
    world.city.open_account("BC-1")
    world.city.open_account("NB-2", sim_changed="2027-01-01T10:00:00+06:00")
    world.city.pay("TX-1", "2027-01-01T23:01", 50000, "BC-1", "NB-2")
    await world.start(rule("NB-C14", "FREEZE", ["TRACE"], kind="TEMPORARY"))
    await world.writes("My money is gone", "BC-1", ref="TX-1")
    await world.answers("REQUEST_FREEZE", ACCEPTED)
    await world.answers("ASK_CALLER", LATER, info="POLICE_REPORT")
    return world


async def minutes_pass(world: World, minutes: int) -> None:
    async with world.database.sessions.begin() as session:
        run = await session.get_one(Run, world.run_id)
        run.clock_at = NOW + timedelta(minutes=minutes)
    await work_on_due_cases(world.services, world.run_id)


async def freezes(world: World) -> list[Freeze]:
    async with world.database.sessions() as session:
        return list(await session.scalars(select(Freeze).order_by(Freeze.city_freeze_id)))


async def test_a_temporary_freeze_is_renewed_once_before_it_ends(world):
    await minutes_pass(world, 5)
    assert len(world.city.sent("REQUEST_FREEZE")) == 1
    await minutes_pass(world, 11)
    await minutes_pass(world, 12)
    assert len(world.city.sent("REQUEST_FREEZE")) == 2

    async with world.database.sessions.begin() as session:
        (await session.scalars(select(Freeze))).one().expires_at = NOW
    await world.answers("REQUEST_FREEZE", {**ACCEPTED, "renewed": True})
    [freeze] = await freezes(world)
    assert freeze.expires_at == NOW + timedelta(minutes=20)
    assert (await world.cases())[0].amount_frozen == 50000


async def test_money_is_frozen_again_after_a_freeze_lapses(world):
    await world.happens("FREEZE_LAPSED", freeze_id="FZ-1", account_id="NB-2", amount=50000)
    assert len(world.city.sent("REQUEST_FREEZE")) == 2
    await world.answers("REQUEST_FREEZE", {**ACCEPTED, "freeze_id": "FZ-2"})
    assert [freeze.status for freeze in await freezes(world)] == ["LAPSED", "ACTIVE"]
    assert len(world.city.sent("REQUEST_FREEZE")) == 2


async def test_the_backend_wakes_up_for_the_next_deadline(world):
    # The freeze ends after 20 city minutes, so it is renewed after 10. A minute is 9 seconds.
    assert await seconds_until_due(world.services, world.run_id) == pytest.approx(90, abs=5)
    async with world.database.sessions.begin() as session:
        (await session.scalars(select(Freeze))).one().kind = "PERMANENT"
    assert await seconds_until_due(world.services, world.run_id) == pytest.approx(495, abs=5)


async def test_one_failing_case_does_not_keep_the_others_open(world):
    world.city.open_account("BC-5")
    world.city.open_account("NB-6")
    world.city.pay("TX-5", "2027-01-01T23:02", 9000, "BC-5", "NB-6")
    await world.writes("Mine too", "BC-5", name="Karim", ref="TX-5")
    del world.city.accounts["NB-6"]
    await minutes_pass(world, 56)
    assert list(world.city.closed) == ["K-1"]


async def test_closing_is_tried_again_every_city_minute(world):
    await minutes_pass(world, 56)
    assert await seconds_until_due(world.services, world.run_id) == 9


async def test_the_city_is_not_contacted_after_the_run_has_ended(world):
    await continue_case(
        world.services, (await world.cases())[0].id, NOW + timedelta(hours=1), closing=True
    )
    assert not world.city.closed
    assert (await world.cases())[0].state == "CLOSED"
