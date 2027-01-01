"""What counts as a theft report, and how far its money is followed."""

import pytest

from app.db.models import Run
from app.engine.recover import recover_run
from app.llm.contract import Intent, LLMResult, StoryType
from app.llm.fallback import FallbackLLMService
from tests.city import World, rule

RECENT_SIM = "2027-01-01T10:00:00+06:00"


class QuestionReader(FallbackLLMService):
    async def understand_message(self, message):
        reading = (await super().understand_message(message)).output
        changes = {"intent": Intent.QUESTION, "story": StoryType.NOT_ABOUT_THEFT}
        return LLMResult(output=reading.model_copy(update=changes))


async def start(database, llm=None) -> World:
    async def reply(run, message, text):
        return {}

    world = World(database, llm)
    world.city.reply = reply
    await world.start(rule("DW-C11", "FREEZE", ["TRACE"]))
    world.city.open_account("DW-1")
    world.city.open_account("DW-2", sim_changed=RECENT_SIM)
    world.city.pay("TX-1", "2027-01-01T23:01", 9000, "DW-1", "DW-2")
    world.city.pay("TX-2", "2027-01-01T23:02", 5000, "DW-2", "CASH")
    return world


async def test_a_question_about_a_payment_is_not_a_theft(database):
    for llm in (QuestionReader(), FallbackLLMService()):
        world = await start(database, llm)
        await world.writes("Did this transfer arrive?", "DW-1", ref="TX-1")
        assert world.city.cases == 0
        assert world.city.actions == []
        async with database.sessions.begin() as session:
            await session.delete(await session.get_one(Run, world.run_id))


async def test_a_theft_that_was_read_as_a_question_is_still_a_theft(database):
    world = await start(database, QuestionReader())
    await world.writes("This was stolen, can you help?", "DW-1", ref="TX-1")
    assert world.city.cases == 1


async def test_only_accounts_that_got_stolen_money_are_looked_up(database):
    world = await start(database)
    world.city.open_account("DW-3")
    world.city.pay("TX-3", "2027-01-01T23:03", 4000, "DW-2", "DW-3")
    for n in range(20):
        world.city.pay(f"TX-{100 + n}", f"2026-11-{n + 1:02}T10:00", 500, "DW-2", f"DW-{100 + n}")
    looked_up = set()
    read = world.city.account_transfers

    async def account_transfers(run, account):
        looked_up.add(account)
        return await read(run, account)

    world.city.account_transfers = account_transfers
    await world.writes("This was stolen", "DW-1", ref="TX-1")
    assert looked_up == {"DW-1", "DW-2", "DW-3"}  # The victim's own, for other stolen parts


class Crash(BaseException):
    """The backend stops, so nothing after this line runs."""


async def test_a_freeze_is_sent_after_a_crash_while_sending_it(database):
    world = await start(database)
    send = world.city.start_action

    async def crash(run, case, action, **options):
        if action["type"] == "REQUEST_FREEZE":
            raise Crash
        return await send(run, case, action, **options)

    world.city.start_action = crash
    with pytest.raises(Crash):
        await world.writes("This was stolen", "DW-1", ref="TX-1")
    world.city.start_action = send
    await recover_run(world.services, world.run_id)
    await world.answers("LIST_REQUESTS", {"requests": []})
    assert [a["amount"] for a in world.city.sent("REQUEST_FREEZE")] == [4000]
