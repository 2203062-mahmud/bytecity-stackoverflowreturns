"""Reports that name no transfer, or one that doesn't exist."""

from datetime import datetime

import pytest
from sqlalchemy import select

from app.db.models import Timeline
from app.engine.claims import amounts, clock_times, transfer_ids
from app.engine.missing_transfer import QUESTIONS
from app.engine.potential_theft import FLAG
from app.llm.contract import AccountRelation, Intent, LLMResult, StoryType
from app.llm.fallback import FallbackLLMService
from tests.city import World, rule
from tests.test_deadlines import minutes_pass


class Reader(FallbackLLMService):
    """Reads every message as a theft."""

    about = AccountRelation.OWN

    async def understand_message(self, message):
        reading = (await super().understand_message(message)).output
        changes = {
            "intent": Intent.THEFT_REPORT, "story": StoryType.UNAUTHORISED, "about": self.about,
        }  # fmt: skip
        return LLMResult(output=reading.model_copy(update=changes))


@pytest.fixture
async def world(database):
    world = World(database, Reader())
    await world.start(rule("DW-C11", "FREEZE", ["TRACE"]))
    for account in ("DW-1", "DW-2", "DW-3", "DW-9"):
        world.city.open_account(account)
    world.city.pay("TX-1", "2027-01-01T23:01", 30000, "DW-1", "DW-2")
    return world


def test_ids_and_amounts_are_read_however_people_write_them():
    assert transfer_ids("tx 12 and TX১৩, not BC-14") == ["TX-12", "TX-13"]
    assert amounts("85 hajar") == amounts("85,000 Tk at 23:10") == amounts("৮৫ হাজার") == {85000}
    assert amounts("1.5 lakh from BC-1029") == {150000}


async def test_the_claimed_amount_finds_the_transfer_without_asking(world):
    await world.writes("30 hajar taka gone!", "DW-1")
    [case] = await world.cases()
    assert (case.transfer_ref, case.amount_stolen) == ("TX-1", 30000)
    assert [a["info"] for a in world.city.sent("ASK_CALLER")] == ["HOW_IT_HAPPENED"]


async def test_the_callers_answer_is_used(world):
    await world.writes("My money is gone", "DW-1")
    assert {a["info"] for a in world.city.sent("ASK_CALLER")} == set(QUESTIONS)
    answer = {"status": "AVAILABLE", "evidence_id": "ST-1", "text": "It is TX-1"}
    await world.answers("ASK_CALLER", answer, info="TRANSACTION_ID")
    [case] = await world.cases()
    assert (case.transfer_ref, case.state) == ("TX-1", "INVESTIGATING")


async def test_a_late_answer_is_waited_for_and_used(world):
    await world.writes("My money is gone", "DW-1", ref="TX-404")
    await world.answers("ASK_CALLER", {"status": "LATER"}, info="TRANSACTION_ID")
    await world.answers("ASK_CALLER", {"status": "NONE"}, info="AMOUNT_AND_TIME")
    assert world.city.closed == {}
    await world.happens(
        "CALLER_UPDATE", message_id="MSG-1", info="TRANSACTION_ID", evidence_id="ST-1",
        text="TX-1", attachments=[],
    )  # fmt: skip
    assert (await world.cases())[0].transfer_ref == "TX-1"


def test_times_are_read_however_people_write_them():
    at = datetime.fromisoformat("2027-01-01T23:03:40+06:00")
    for text in ("23:03", "11:03 pm", "11:03 p.m.", "রাত ১১:০৩", "11:03 amar taka"):
        [time] = clock_times(text)
        assert time.minutes_from(at) == 0, text
    assert clock_times("11:03 am")[0].minutes_from(at) == 12 * 60
    assert clock_times("11 PM")[0].minutes_from(at) == 3
    assert clock_times("30000 Tk in 2 payments, 99:10") == []


@pytest.mark.parametrize("about", [AccountRelation.OWN, AccountRelation.UNKNOWN])
async def test_an_attached_transfer_of_a_stranger_is_not_believed(world, about):
    world.services.llm.about = about
    world.city.accounts["DW-9"]["sim_changed"] = "2027-01-01T10:00:00+06:00"
    world.city.pay("TX-5", "2027-01-01T23:02", 70000, "DW-3", "DW-9")
    await world.writes("This was stolen from me", "DW-1", ref="TX-5")
    for info in QUESTIONS:
        await world.answers("ASK_CALLER", {"status": "NONE"}, info=info)
    assert world.city.sent("REQUEST_FREEZE") == []
    assert world.city.closed["K-1"]["outcome"] == "REJECTED"
    assert world.city.closed["K-1"]["evidence"] == []


async def test_a_relative_can_attach_the_victims_transfer(world):
    world.services.llm.about = AccountRelation.SOMEONE_ELSE
    await world.writes("This was stolen from my mother", "DW-9", ref="TX-1")
    assert (await world.cases())[0].transfer_ref == "TX-1"


async def test_someone_elses_transfer_is_not_believed(world):
    world.city.pay("TX-5", "2027-01-01T23:02", 7000, "DW-3", "DW-9")
    await world.writes("TX-5 was stolen from me", "DW-1")
    for info in QUESTIONS:
        await world.answers("ASK_CALLER", {"status": "NONE"}, info=info)
    assert world.city.closed["K-1"]["outcome"] == "REJECTED"
    assert world.city.sent("REQUEST_FREEZE") == []


async def test_we_do_not_guess_between_two_payments(world):
    world.city.pay("TX-6", "2027-01-01T23:03", 30000, "DW-1", "DW-3")
    await world.writes("30 hajar taka gone!", "DW-1")
    assert (await world.cases())[0].transfer_ref is None


@pytest.mark.parametrize(
    "said, found", [("23:03", "TX-6"), ("11:01 pm", "TX-1"), ("23:00", None), ("20:00", None)]
)
async def test_the_time_tells_equal_payments_apart(world, said, found):
    world.city.pay("TX-6", "2027-01-01T23:03", 30000, "DW-1", "DW-3")
    await world.writes("30 hajar taka gone!", "DW-1")
    answer = {"status": "AVAILABLE", "evidence_id": "ST-1", "text": f"30000 Tk at {said}"}
    await world.answers("ASK_CALLER", answer, info="AMOUNT_AND_TIME")
    assert (await world.cases())[0].transfer_ref == found


async def test_a_theft_is_recognised_while_the_models_are_down(database):
    world = World(database)
    await world.start(rule("DW-C11", "FREEZE", ["TRACE"]))
    for account in ("DW-1", "DW-2"):
        world.city.open_account(account)
    world.city.pay("TX-1", "2027-01-01T23:01", 30000, "DW-1", "DW-2")
    await world.writes("TX-1 was stolen from me, 30000 Tk", "DW-1")
    assert (await world.cases())[0].transfer_ref == "TX-1"


async def test_a_report_against_an_honest_receiver_is_rejected(world):
    usual = [{"month": "2026-12", "in": 90000, "out": 90000, "count": 9}]
    world.city.open_account("DW-2", monthly=usual)
    await world.writes("This was stolen", "DW-1", ref="TX-1")
    await minutes_pass(world, 56)
    assert world.city.closed["K-1"]["outcome"] == "REJECTED"
    assert world.city.sent("REQUEST_FREEZE") == []


async def test_a_theft_that_ended_at_an_honest_shop_is_lost(world):
    world.city.open_account("DW-3", type="MERCHANT")
    world.city.pay("TX-8", "2027-01-01T23:02", 30000, "DW-2", "DW-3")
    await world.writes("This was stolen", "DW-1", ref="TX-1")
    await minutes_pass(world, 56)
    assert world.city.closed["K-1"]["outcome"] == "LOST"


async def test_a_relative_who_knows_only_a_name_and_an_amount_is_a_duplicate(world):
    await world.writes("30 hajar taka gone!", "DW-1", name="Rahima Khatun")
    world.services.llm.about = AccountRelation.SOMEONE_ELSE
    await world.writes("My mother Rahima Khatun lost 30000", "DW-9", name="Tanvir")
    closing = world.city.closed["K-2"]
    assert closing["outcome"] == "DUPLICATE"
    assert "30000" not in closing["message_to_caller"]


async def test_money_paid_out_as_cash_is_lost_not_an_error(world):
    world.city.pay("TX-7", "2027-01-01T23:04", 9000, "DW-1", "CASH")
    await world.writes("Someone took 9,000 Tk", "DW-1", ref="TX-7")
    assert world.city.closed["K-1"]["outcome"] == "LOST"


async def test_payments_that_add_up_are_flagged_and_the_caller_is_asked(world):
    world.city.pay("TX-7", "2027-01-01T23:05", 20000, "DW-1", "DW-3")
    await world.writes("50 hajar taka gone!", "DW-1")
    [case] = await world.cases()
    assert case.transfer_ref is None
    assert "RECIPIENT" in {a["info"] for a in world.city.sent("ASK_CALLER")}
    assert await _notes(world, case) == [
        "Potential theft: Payments TX-1 (30000 Tk), TX-7 (20000 Tk) add up to the amount the "
        "caller named. We ask the caller who received the money before we act."
    ]


async def test_a_caller_who_names_a_receiver_confirms_the_parts(world):
    world.city.pay("TX-7", "2027-01-01T23:05", 20000, "DW-1", "DW-3")
    await world.writes("50 hajar taka gone!", "DW-1")
    answer = {"status": "AVAILABLE", "evidence_id": "ST-1", "text": "I sent it to DW-3"}
    await world.answers("ASK_CALLER", answer, info="RECIPIENT")
    [case] = await world.cases()
    assert (case.transfer_ref, case.more_transfers, case.amount_stolen) == ("TX-1", ["TX-7"], 50000)


async def test_unconfirmed_parts_are_never_frozen(world):
    world.city.pay("TX-7", "2027-01-01T23:05", 20000, "DW-1", "DW-3")
    await world.writes("50 hajar taka gone!", "DW-1")
    answer = {"status": "AVAILABLE", "evidence_id": "ST-1", "text": "Someone called Karim"}
    await world.answers("ASK_CALLER", answer, info="RECIPIENT")
    for info in ("TRANSACTION_ID", "AMOUNT_AND_TIME"):
        await world.answers("ASK_CALLER", {"status": "NONE"}, info=info)
    assert world.city.sent("REQUEST_FREEZE") == []
    assert "did not confirm who received the money" in world.city.closed["K-1"]["report_to_bank"]


async def test_the_receivers_name_tells_equal_payments_apart(world):
    world.city.pay("TX-6", "2027-01-01T23:03", 30000, "DW-1", "DW-3")
    await world.writes("30 hajar taka gone!", "DW-1")
    answer = {"status": "AVAILABLE", "evidence_id": "ST-1", "text": "I paid dw-3"}
    await world.answers("ASK_CALLER", answer, info="RECIPIENT")
    assert (await world.cases())[0].transfer_ref == "TX-6"


async def test_a_caller_who_never_answers_is_not_called_a_liar(world):
    await world.writes("My money is gone", "DW-1")
    await minutes_pass(world, 56)
    report = world.city.closed["K-1"]["report_to_bank"]
    assert "had not answered our questions in time" in report


async def _notes(world, case) -> list[str]:
    async with world.database.sessions() as session:
        notes = await session.scalars(
            select(Timeline.title).where(Timeline.case_id == case.id, Timeline.type == FLAG)
        )
        return list(notes)
