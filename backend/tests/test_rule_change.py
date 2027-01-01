"""A rule is withdrawn during the run, and our freezes must meet the new one."""

from datetime import datetime

import pytest
from sqlalchemy import select

from app.db.models import Freeze, RulePolicyRow
from app.engine.clock import city_clock
from app.llm.contract import CompiledDocument, LLMCall, LLMResult, RulePolicy
from app.llm.fallback import FallbackLLMService
from app.rules.gate import _channel
from app.rules.load import load_run_documents, policies_for
from tests.city import NOW, World, rule

OLD = "1. Freezing\nOne request may freeze up to 50,000 Tk. Send separate requests. Needs a trace."
NEW = f"{OLD}\nIt also needs the caller's statement."


def document(id: str, text: str, **fields) -> dict:
    return {
        "id": id, "issuer": "DOEL", "title": "Freeze rules", "issued": "2026-10-01",
        "effective": "2026-10-01", "replaces": None, "body": text, **fields,
    }  # fmt: skip


async def frozen_theft(database, *, statement: bool) -> World:
    world = World(database)
    world.city.open_account("DW-1")
    world.city.open_account("DW-2", sim_changed="2027-01-01T10:00:00+06:00")
    world.city.pay("TX-1", "2027-01-01T23:01", 30000, "DW-1", "DW-2")
    await world.start(rule("DW-C11", "FREEZE", ["TRACE"]))
    await world.writes("My money is gone", "DW-1", ref="TX-1")
    if statement:
        answer = {"status": "AVAILABLE", "evidence_id": "ST-1", "text": "A fake call"}
        await world.answers("ASK_CALLER", answer)
    await world.answers(
        "REQUEST_FREEZE", {"status": "ACCEPTED", "freeze_id": "FZ-1", "kind": "PERMANENT"}
    )
    return world


async def change_the_rule(world: World) -> None:
    world.city.documents = [
        document("DW-C11", OLD, withdrawn_at=NOW.isoformat()),
        document("DW-C12", NEW, effective="2027-01-01"),
    ]
    await world.happens(
        "RULE_CHANGE", bank="DOEL", withdrawn="DW-C11", document=world.city.documents[1],
        freezes_under_review=["FZ-1"],
    )  # fmt: skip


async def the_freeze(world: World) -> Freeze:
    async with world.database.sessions() as session:
        return (await session.scalars(select(Freeze))).one()


async def test_a_withdrawn_document_gives_no_rules(database):
    world = await frozen_theft(database, statement=True)
    await change_the_rule(world)
    async with database.sessions() as session:
        rules = list(await session.scalars(select(RulePolicyRow)))
    assert {row.basis for row in rules} == {"DW-C12"}


async def test_a_permanent_freeze_is_confirmed_under_the_new_rule(database):
    world = await frozen_theft(database, statement=True)
    first_closing = world.city.closed["K-1"]
    assert first_closing["outcome"] == "RECOVERED"
    await change_the_rule(world)
    [request] = world.city.sent("CONFIRM_FREEZE")
    assert (request["freeze_id"], request["basis"]) == ("FZ-1", "DW-C12")
    assert {"TX-1", "ST-1"} <= set(request["evidence"])
    await world.answers("CONFIRM_FREEZE", {"status": "ACCEPTED"})
    freeze = await the_freeze(world)
    assert (freeze.status, freeze.basis) == ("ACTIVE", "DW-C12")
    [case] = await world.cases()
    assert (case.state, case.outcome, case.amount_frozen) == ("CLOSED", "RECOVERED", 30000)
    assert world.city.closed["K-1"] is first_closing  # The city takes one closing only.


async def test_a_confirmation_waits_for_the_evidence_that_the_new_rule_needs(database):
    world = await frozen_theft(database, statement=False)
    await change_the_rule(world)
    assert world.city.sent("CONFIRM_FREEZE") == []
    answer = {"status": "AVAILABLE", "evidence_id": "ST-1", "text": "A fake call"}
    await world.answers("ASK_CALLER", answer)
    assert "ST-1" in world.city.sent("CONFIRM_FREEZE")[0]["evidence"]
    await world.answers("CONFIRM_FREEZE", {"status": "REJECTED", "reason": "EVIDENCE_MISSING"})
    assert len(world.city.sent("CONFIRM_FREEZE")) == 1


async def test_rules_follow_the_citys_clock_and_not_utc(database):
    world = World(database)
    await world.start()
    from app.db.models import ChannelRuleRow, Run

    async with database.sessions() as session:
        run = await session.get_one(Run, world.run_id)
    night = ChannelRuleRow(
        channel="NIGHT",
        from_time=datetime(2027, 1, 1, 23, 0).time(),
        until_time=datetime(2027, 1, 1, 6, 0).time(),
    )
    city_now = city_clock(run).now(run.clock_real)
    assert _channel([night], city_now.timetz().replace(tzinfo=None)) == "NIGHT"


class Replacer(FallbackLLMService):
    """DW-C20 says that it replaces a section of DW-C11."""

    async def compile_document(self, document):
        freeze = RulePolicy(
            action="FREEZE", section="1", basis=document.id, required_evidence=["TRACE"]
        )
        replaces = ["DW-C11 section 1"] if document.id == "DW-C20" else []
        compiled = CompiledDocument(
            document_id=document.id, policies=[freeze], replaces_sections=replaces
        )
        return LLMResult(output=compiled, calls=[LLMCall.model_construct()])


@pytest.mark.parametrize(
    "effective, in_force",
    [("2027-03-01", {"DW-C1", "DW-C11"}), ("2026-12-01", {"DW-C1", "DW-C20"})],
)
async def test_a_circular_replaces_nothing_before_it_is_in_force(database, effective, in_force):
    world = World(database, Replacer())
    await world.start()
    dates = {"DW-C1": "2026-01-01", "DW-C11": "2026-01-01", "DW-C20": effective}
    world.city.documents = [
        {
            "id": id, "issuer": "DOEL", "title": "Fraud freezes", "body": f"Freeze rules of {id}",
            "issued": "2026-01-01", "effective": date, "replaces": None,
        }
        for id, date in dates.items()
    ]  # fmt: skip
    await load_run_documents(world.services, world.run_id, "R-1")
    rules = await policies_for(world.services, world.run_id, "DOEL")
    assert {rule.basis for rule in rules} == in_force


class Reader(FallbackLLMService):
    def __init__(self) -> None:
        self.read = []

    async def compile_document(self, document):
        self.read.append(document.id)
        compiled = CompiledDocument(document_id=document.id, policies=[])
        return LLMResult(output=compiled, calls=[LLMCall.model_construct()])


async def test_a_document_is_paid_for_once_and_read_again_when_it_changes(database):
    world = World(database, Reader())
    await world.start()
    world.city.documents = [document("DW-C11", OLD)]
    for _ in range(2):
        await load_run_documents(world.services, world.run_id, "R-1")
    assert world.services.llm.read == ["DW-C11"]
    world.city.documents = [document("DW-C11", NEW)]
    await load_run_documents(world.services, world.run_id, "R-1")
    assert world.services.llm.read == ["DW-C11", "DW-C11"]
