"""The bank doesn't answer a freeze request. Only its list of requests tells what happened."""

import pytest
from sqlalchemy import select

from app.city.errors import OutcomeUnknownError
from app.db.models import Freeze
from app.engine.recover import recover_run
from tests.city import NOW, World, rule

REQUEST = {"account_id": "OH-2", "amount": 25000, "basis": "OH-M05", "sent_at": NOW.isoformat()}
ACCEPTED = {**REQUEST, "status": "ACCEPTED", "freeze_id": "FZ-5", "kind": "PERMANENT"}


@pytest.fixture
async def world(database):
    world = World(database)
    world.city.open_account("BC-1")
    world.city.open_account("OH-2", sim_changed="2027-01-01T10:00:00+06:00")
    world.city.pay("TX-1", "2027-01-01T23:01", 25000, "BC-1", "OH-2")
    start_action = world.city.start_action

    async def first_freeze_gets_no_answer(run, case, action, **options):
        answer = await start_action(run, case, action, **options)
        if action["type"] == "REQUEST_FREEZE" and len(world.city.sent("REQUEST_FREEZE")) == 1:
            raise OutcomeUnknownError("BANK_TIMEOUT")
        return answer

    world.city.start_action = first_freeze_gets_no_answer
    await world.start(rule("OH-M05", "FREEZE", ["TRACE"]))
    await world.writes("My money is gone", "BC-1", ref="TX-1")
    await recover_run(world.services, world.run_id)
    return world


async def listed(world: World, *requests: dict) -> None:
    await world.answers("LIST_REQUESTS", {"requests": list(requests)})


async def test_a_freeze_found_on_the_list_counts_as_recovered(world):
    await listed(world, ACCEPTED)
    async with world.database.sessions() as session:
        freeze = (await session.scalars(select(Freeze))).one()
    assert (freeze.city_freeze_id, freeze.amount, freeze.bank) == ("FZ-5", 25000, "OHB")
    assert world.city.closed["K-1"]["outcome"] == "RECOVERED"
    assert len(world.city.sent("REQUEST_FREEZE")) == 1


async def test_we_list_again_while_the_bank_is_deciding(world):
    await listed(world, {**REQUEST, "status": "PENDING"})
    await recover_run(world.services, world.run_id)
    assert len(world.city.sent("LIST_REQUESTS")) == 2
    await listed(world, ACCEPTED)
    assert world.city.closed["K-1"]["outcome"] == "RECOVERED"
    assert len(world.city.sent("LIST_REQUESTS")) == 2


async def test_a_request_that_never_arrived_is_sent_again(world):
    await listed(world)
    assert len(world.city.sent("REQUEST_FREEZE")) == 2
    await world.answers("REQUEST_FREEZE", {"status": "ACCEPTED", "freeze_id": "FZ-1"})
    assert world.city.closed["K-1"]["outcome"] == "RECOVERED"
