"""Many messages at once: they are read together, and deadlines don't wait for the row."""

import asyncio
import uuid
from datetime import timedelta

from sqlalchemy import select

from app.db.models import Action, Event, Run
from app.engine.deadlines import work_on_due_cases
from app.engine.dispatcher import Dispatcher
from app.engine.handlers import HANDLERS
from app.engine.lanes import lanes_by_case
from app.engine.read_ahead import ReadAhead
from app.llm.fallback import FallbackLLMService
from tests.city import NOW, World, rule


def message(number: int) -> dict:
    customer = {"id": f"C-{number}", "name": "A", "accounts": [f"DW-{number}"]}
    return {
        "id": f"MSG-{number}", "run_id": "R-1", "at": NOW.isoformat(), "bank": "DOEL",
        "text": "Hello", "customer": customer, "attachments": [], "transfer_ref": None,
    }  # fmt: skip


class SlowModel(FallbackLLMService):
    """Answers only when all three messages are being read at the same time."""

    def __init__(self) -> None:
        self.together = asyncio.Barrier(3)
        self.calls = 0

    async def understand_message(self, question):
        self.calls += 1
        await self.together.wait()
        return await super().understand_message(question)


async def store(world: World, number: int, kind: str, payload: dict) -> None:
    async with world.database.sessions.begin() as session:
        session.add(
            Event(
                run_id=world.run_id, n=number, kind=kind, at=NOW,
                payload=payload, received_real=NOW,
            )
        )  # fmt: skip


async def test_waiting_messages_are_read_at_the_same_time_and_once(database):
    world = World(database)
    await world.start()
    for number in (1, 2, 3):
        await store(world, number, "MESSAGE", message(number))
    model = SlowModel()
    reading = ReadAhead(database.sessions, model)
    await reading.start(world.run_id)
    async with asyncio.timeout(5):
        for number in (1, 2, 3, 1):
            await reading.result(world.run_id, message(number))
    assert model.calls == 3


async def test_a_freeze_is_renewed_while_events_still_wait(database, monkeypatch):
    world = World(database)
    world.city.open_account("DW-1")
    world.city.open_account("NB-2", sim_changed="2027-01-01T10:00:00+06:00")
    world.city.pay("TX-1", "2027-01-01T23:01", 50000, "DW-1", "NB-2")
    await world.start(rule("NB-C14", "FREEZE", ["TRACE"], kind="TEMPORARY"))
    await world.writes("This was stolen", "DW-1", ref="TX-1")
    await world.answers(
        "REQUEST_FREEZE", {"status": "ACCEPTED", "freeze_id": "FZ-1", "kind": "TEMPORARY"}
    )
    async with database.sessions.begin() as session:
        (await session.get_one(Run, world.run_id)).clock_at = NOW + timedelta(minutes=12)
    renewed_at = []

    async def count_requests(services, event):
        renewed_at.append(len(world.city.sent("REQUEST_FREEZE")))

    monkeypatch.setitem(HANDLERS, "RULE_CHANGE", count_requests)
    for number in (901, 902):
        await store(world, -number, "RULE_CHANGE", {})
    await Dispatcher(world.services)._process_stored(world.run_id)
    assert renewed_at == [1, 2]


async def two_cases(world: World) -> dict[str, uuid.UUID]:
    for thief in ("DW-2", "DW-4"):
        world.city.open_account(thief, sim_changed="2027-01-01T10:00:00+06:00")
    for victim in ("DW-1", "DW-3"):
        world.city.open_account(victim)
    world.city.pay("TX-1", "2027-01-01T23:01", 20000, "DW-1", "DW-2")
    world.city.pay("TX-2", "2027-01-01T23:01", 9000, "DW-3", "DW-4")
    await world.start(rule("DW-C11", "FREEZE", ["TRACE"]))
    await world.writes("This was stolen", "DW-1", ref="TX-1")
    await world.writes("This was stolen", "DW-3", name="Karim", ref="TX-2")
    return {case.transfer_ref: case.id for case in await world.cases()}


async def test_events_of_two_cases_go_side_by_side_and_others_alone(database):
    world = World(database)
    await two_cases(world)
    seen = [("DW-2", 501), ("DW-4", 502), ("DW-2", 503)]
    for account, number in seen:
        await store(world, number, "TRANSFER_SEEN", {"account_id": account, "transfer": {}})
    await store(world, 504, "RULE_CHANGE", {})
    await store(world, 505, "TRANSFER_SEEN", {"account_id": "DW-4", "transfer": {}})
    async with database.sessions() as session:
        events = {e.n: e for e in await session.scalars(select(Event).where(Event.n > 500))}
    lanes = await lanes_by_case(database.sessions, events[501])
    assert [[event.n for event in lane] for lane in lanes] == [[501, 503], [502]]
    lanes = await lanes_by_case(database.sessions, events[504])
    assert [[event.n for event in lane] for lane in lanes] == [[504]]


async def test_an_answer_that_still_waits_in_the_row_counts_at_the_end(database):
    world = World(database)
    await two_cases(world)
    accepted = {"status": "ACCEPTED", "kind": "PERMANENT"}

    async def action(run, action_id):
        async with database.sessions() as session:
            query = select(Action).where(Action.city_action_id == action_id)
            found = await session.scalar(query)
        frozen = found.type == "REQUEST_FREEZE"
        return {"result": {**accepted, "freeze_id": f"FZ-{action_id}"} if frozen else None}

    world.city.action = action
    async with database.sessions.begin() as session:
        (await session.get_one(Run, world.run_id)).clock_at = NOW + timedelta(minutes=58)
    await work_on_due_cases(world.services, world.run_id)
    assert {c["outcome"] for c in world.city.closed.values()} == {"RECOVERED"}
