"""Several transfers, several messages, several victims, and banks that fail for a while."""

from datetime import timedelta

import pytest
from sqlalchemy import select

from app.city.errors import CityError, OutcomeUnknownError
from app.db.models import Action, Run
from app.engine.deadlines import work_on_due_cases
from app.engine.recover import recover_run
from tests.city import NOW, World, rule

SIM = "2027-01-01T10:00:00+06:00"
ACCEPTED = {"status": "ACCEPTED", "freeze_id": "FZ-1", "kind": "PERMANENT"}


@pytest.fixture
async def world(database) -> World:
    world = World(database)
    world.city.open_account("DW-1")
    for thief in ("DW-2", "DW-3", "DW-4"):
        world.city.open_account(thief, sim_changed=SIM)
    await world.start(rule("DW-C11", "FREEZE", ["TRACE"]))
    return world


def frozen_requests(world: World) -> dict[str, int]:
    return {r["account_id"]: r["amount"] for r in world.city.sent("REQUEST_FREEZE")}


async def actions(world: World, kind: str) -> list[Action]:
    async with world.database.sessions() as session:
        return list(await session.scalars(select(Action).where(Action.type == kind)))


async def at_minute(world: World, minute: int) -> None:
    async with world.database.sessions.begin() as session:
        (await session.get_one(Run, world.run_id)).clock_at = NOW + timedelta(minutes=minute)
    await work_on_due_cases(world.services, world.run_id)


# Money taken in parts


async def test_every_part_of_a_theft_is_followed(world):
    world.city.pay("TX-1", "2027-01-01T23:03", 20000, "DW-1", "DW-2")
    world.city.pay("TX-2", "2027-01-01T23:04", 22000, "DW-1", "DW-3")
    world.city.pay("TX-3", "2027-01-01T23:05", 18000, "DW-1", "DW-4")
    await world.writes("60 hajar taka churi hoise", "DW-1", ref="TX-1")
    assert frozen_requests(world) == {"DW-2": 20000, "DW-3": 22000, "DW-4": 18000}
    [case] = await world.cases()
    assert (case.amount_stolen, set(case.more_transfers)) == (60000, {"TX-2", "TX-3"})


async def test_a_part_that_looks_quiet_is_frozen_with_the_others(world):
    """Alone, a first payment into a salary account proves nothing. As one of several parts of
    the same theft, it does.
    """
    world.city.open_account("DW-7", type="SALARY")
    world.city.pay("TX-1", "2027-01-01T23:03", 20000, "DW-1", "DW-2")
    world.city.pay("TX-2", "2027-01-01T23:04", 18000, "DW-1", "DW-7")
    await world.writes("38 hajar taka churi hoise", "DW-1", ref="TX-1")
    assert frozen_requests(world) == {"DW-2": 20000, "DW-7": 18000}


async def test_ordinary_payments_are_not_called_stolen(world):
    world.city.open_account("DW-5", type="MERCHANT")
    world.city.open_account("DW-6")
    world.city.pay("TX-0", "2026-12-01T10:00", 700, "DW-1", "DW-6")
    world.city.pay("TX-1", "2027-01-01T23:03", 20000, "DW-1", "DW-2")
    world.city.pay("TX-2", "2027-01-01T23:04", 3000, "DW-1", "DW-5")  # A shop
    world.city.pay("TX-3", "2027-01-01T23:05", 3000, "DW-1", "DW-6")  # Someone they know
    world.city.pay("TX-4", "2027-01-01T23:06", 300, "DW-1", "DW-3")  # Small
    world.city.pay("TX-5", "2027-01-01T20:00", 9000, "DW-1", "DW-4")  # Hours earlier
    await world.writes("This was stolen", "DW-1", ref="TX-1")
    assert (await world.cases())[0].more_transfers == []


async def test_a_caller_who_names_the_amount_is_believed(world):
    world.city.pay("TX-1", "2027-01-01T23:03", 20000, "DW-1", "DW-2")
    world.city.pay("TX-2", "2027-01-01T23:04", 7000, "DW-1", "DW-3")
    await world.writes("20,000 Tk was stolen", "DW-1", ref="TX-1")
    assert frozen_requests(world) == {"DW-2": 20000}


# One case for each theft


async def test_a_second_message_joins_the_callers_open_case(world):
    world.city.pay("TX-1", "2027-01-01T23:03", 20000, "DW-1", "DW-2")
    await world.writes("This was stolen", "DW-1", ref="TX-1")
    await world.writes("Please hurry, the thief is still there, my money was stolen", "DW-1")
    assert world.city.cases == 1


async def test_another_theft_of_the_same_customer_is_another_case(world):
    world.city.pay("TX-1", "2027-01-01T23:03", 20000, "DW-1", "DW-2")
    world.city.pay("TX-8", "2027-01-01T20:03", 4000, "DW-1", "DW-3")
    await world.writes("This was stolen", "DW-1", ref="TX-1")
    await world.writes("TX-8 was stolen as well", "DW-1", ref="TX-8")
    assert world.city.cases == 2


async def test_a_case_that_was_opened_just_before_a_crash_is_found_again(world):
    async def already_open(run, messages):
        raise CityError(409, "MESSAGE_IN_CASE", "…", {"case_id": "K-7"})

    world.city.open_case = already_open
    world.city.pay("TX-1", "2027-01-01T23:03", 20000, "DW-1", "DW-2")
    await world.writes("This was stolen", "DW-1", ref="TX-1")
    assert (await world.cases())[0].city_case_id == "K-7"
    assert frozen_requests(world) == {"DW-2": 20000}


async def test_two_victims_of_one_thief_both_get_what_is_left(world):
    """20,000 and 20,000 arrive, and 20,000 leaves: the 20,000 still there must be frozen."""
    world.city.open_account("DW-9")
    world.city.pay("TX-1", "2027-01-01T23:01", 20000, "DW-1", "DW-2")
    world.city.pay("TX-2", "2027-01-01T23:02", 20000, "DW-9", "DW-2")
    world.city.pay("TX-3", "2027-01-01T23:04", 20000, "DW-2", "CASH")
    await world.writes("This was stolen", "DW-1", ref="TX-1")
    await world.writes("This was stolen", "DW-9", name="Karim", ref="TX-2")
    assert sum(r["amount"] for r in world.city.sent("REQUEST_FREEZE")) == 20000


async def test_stolen_money_that_arrives_later_is_frozen_too(world):
    world.city.pay("TX-1", "2027-01-01T23:01", 20000, "DW-1", "DW-2")
    world.city.pay("TX-2", "2027-01-01T23:02", 8000, "DW-2", "DW-3")
    await world.writes("This was stolen", "DW-1", ref="TX-1")
    await world.answers("REQUEST_FREEZE", ACCEPTED, account_id="DW-3")
    world.city.pay("TX-3", "2027-01-01T23:12", 12000, "DW-2", "DW-3")
    seen = {"ref": "TX-3"}
    await world.happens("TRANSFER_SEEN", action_id="A-9", account_id="DW-2", transfer=seen)
    later = [r["amount"] for r in world.city.sent("REQUEST_FREEZE") if r["account_id"] == "DW-3"]
    assert later == [8000, 12000]


# Banks that don't answer


async def test_a_freeze_is_sent_again_when_the_bank_is_back(world):
    send = world.city.start_action

    async def bank_is_down(*args, **kwargs):
        raise CityError(503, "BANK_UNAVAILABLE", "…")

    world.city.start_action = bank_is_down
    world.city.pay("TX-1", "2027-01-01T23:01", 20000, "DW-1", "DW-2")
    await world.writes("This was stolen", "DW-1", ref="TX-1")
    world.city.start_action = send
    await recover_run(world.services, world.run_id)
    assert frozen_requests(world) == {"DW-2": 20000}
    assert [a["info"] for a in world.city.sent("ASK_CALLER")] == ["HOW_IT_HAPPENED"]
    [request] = await actions(world, "REQUEST_FREEZE")
    assert (request.status, request.problem) == ("SENT", "BANK_UNAVAILABLE")


async def test_a_late_answer_in_the_last_minutes_still_counts(world):
    world.city.pay("TX-1", "2027-01-01T23:01", 20000, "DW-1", "DW-2")
    await world.writes("This was stolen", "DW-1", ref="TX-1")
    await at_minute(world, 56)
    assert world.city.closed == {}
    await world.answers("REQUEST_FREEZE", ACCEPTED)
    await at_minute(world, 57)
    assert world.city.closed["K-1"]["outcome"] == "RECOVERED"


async def test_a_case_closes_in_time_even_if_the_bank_never_answers(world):
    world.city.pay("TX-1", "2027-01-01T23:01", 20000, "DW-1", "DW-2")
    await world.writes("This was stolen", "DW-1", ref="TX-1")
    await at_minute(world, 58)
    assert "20000 Tk" in world.city.closed["K-1"]["report_to_bank"].replace(",", "")
    assert "not answered" in world.city.closed["K-1"]["report_to_bank"]


async def test_a_timeout_is_remembered_for_the_failures_page(world):
    async def timeout(*args, **kwargs):
        raise OutcomeUnknownError("no answer")

    world.city.start_action = timeout
    world.city.pay("TX-1", "2027-01-01T23:01", 20000, "DW-1", "DW-2")
    await world.writes("This was stolen", "DW-1", ref="TX-1")
    [request] = await actions(world, "REQUEST_FREEZE")
    assert (request.status, request.problem) == ("UNKNOWN", "BANK_TIMEOUT")


# Watching and telling


async def test_an_honest_looking_receiver_is_watched(world):
    world.city.open_account(
        "DW-7",
        type="BUSINESS",
        monthly=[{"month": "2026-12", "in": 90000, "out": 80000, "count": 9}],
    )
    world.city.pay("TX-1", "2027-01-01T23:01", 20000, "DW-1", "DW-7")
    await world.writes("This was stolen", "DW-1", ref="TX-1")
    [watch] = world.city.sent("WATCH_ACCOUNT")
    assert (watch["account_id"], watch["minutes"]) == ("DW-7", 30)
    ended = (NOW - timedelta(minutes=1)).isoformat()
    await world.answers("WATCH_ACCOUNT", {"account_id": "DW-7", "ends_at": ended})
    assert len(world.city.sent("WATCH_ACCOUNT")) == 2


async def test_a_relative_is_told_nothing_about_the_money(world):
    world.city.pay("TX-1", "2027-01-01T23:01", 20000, "DW-1", "DW-2")
    world.city.open_account("DW-8")
    heard = []
    write = world.services.llm.write_closing

    async def write_closing(closing):
        heard.append(closing)
        return await write(closing)

    world.services.llm.write_closing = write_closing
    await world.writes("TX-1 was stolen from my wife", "DW-8", name="Husband", ref="TX-1")
    async with world.database.sessions.begin() as session:
        case = (await world.cases())[0]
        (await session.merge(case)).transfer_ref = "TX-1"
    from app.engine.closing import close_case

    await close_case(world.services, case, NOW)
    [closing] = heard
    assert closing.next_steps == []
    assert "20000" not in " ".join(closing.caller_facts)
    assert "LOST" not in " ".join(closing.caller_facts)


async def test_a_victim_is_told_that_blocked_money_is_not_back_yet(world):
    heard = []
    write = world.services.llm.write_closing

    async def write_closing(closing):
        heard.append(closing)
        return await write(closing)

    world.services.llm.write_closing = write_closing
    world.city.pay("TX-1", "2027-01-01T23:01", 20000, "DW-1", "DW-2")
    await world.writes("This was stolen", "DW-1", ref="TX-1")
    await world.answers("REQUEST_FREEZE", ACCEPTED)
    facts = " ".join(heard[0].caller_facts)
    assert "20000 Tk" in facts and "not back in your account" in facts
    assert "RECOVERED" not in facts
