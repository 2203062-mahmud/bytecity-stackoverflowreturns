"""When a freeze is released, and when it stays."""

import pytest

from app.llm.contract import (
    CallerAnswerReading,
    CheckedClaim,
    ClaimStatus,
    Intent,
    LLMResult,
)
from app.llm.fallback import FallbackLLMService
from tests.city import World, rule

SALARY = {"status": "AVAILABLE", "evidence_id": "ST-1", "text": "Salary from my employer"}


def needs_statement():
    return rule("NB-M03", "RELEASE", ["ACCOUNT_CHECK", "STATEMENT"])


class Reader(FallbackLLMService):
    """Finds one claim in every answer, with a result that the test chooses."""

    status = ClaimStatus.SUPPORTED

    async def understand_message(self, message):
        reading = (await super().understand_message(message)).output
        return LLMResult(output=reading.model_copy(update={"intent": Intent.RELEASE_REQUEST}))

    async def read_caller_answer(self, answer):
        claim = CheckedClaim(claim="Salary", status=self.status, record_ids=["TX-9"])
        return LLMResult(output=CallerAnswerReading(summary="Says salary.", claims=[claim]))


@pytest.fixture
async def world(database):
    """NB-1 was paid by OH-5 tonight, and that money is frozen."""
    world = World(database, Reader())
    world.city.open_account("OH-5", "BUSINESS")
    freeze = {"freeze_id": "FZ-9", "amount": 32000, "status": "ACTIVE"}
    world.city.open_account("NB-1", "SALARY", freezes=[freeze])
    world.city.pay("TX-9", "2027-01-01T20:00", 32000, "OH-5", "NB-1", "salary")
    return world


def paid_before(world: World) -> None:
    for month in ("10", "11", "12"):
        world.city.pay(f"TX-{month}", f"2026-{month}-01T10:00", 32000, "OH-5", "NB-1", "salary")


async def ask_for_release(world: World, rule_in_force, answer: dict = SALARY) -> None:
    await world.start(rule_in_force)
    await world.writes("Please release my money", "NB-1")
    assert world.city.sent("RELEASE_FREEZE") == []
    await world.answers("ASK_CALLER", answer)


async def test_a_true_explanation_releases_the_money(world):
    paid_before(world)
    await ask_for_release(world, needs_statement())
    [request] = world.city.sent("RELEASE_FREEZE")
    assert request["freeze_id"] == "FZ-9"
    assert set(request["evidence"]) == {"NB-1", "TX-9", "ST-1"}
    await world.answers("RELEASE_FREEZE", {"status": "ACCEPTED", "freeze_id": "FZ-9"})
    assert world.city.closed["K-1"]["outcome"] == "RELEASED"
    assert (await world.cases())[0].outcome == "RELEASED"


async def test_a_sender_who_never_paid_before_is_not_an_employer(world):
    await ask_for_release(world, needs_statement())
    assert world.city.sent("RELEASE_FREEZE") == []
    assert world.city.closed["K-1"]["outcome"] == "RELEASE_REFUSED"


@pytest.mark.parametrize("status", [ClaimStatus.CONTRADICTED, ClaimStatus.NOT_FOUND])
async def test_an_explanation_that_the_records_do_not_confirm_is_refused(world, status):
    paid_before(world)
    world.services.llm.status = status
    await ask_for_release(world, needs_statement())
    assert world.city.sent("RELEASE_FREEZE") == []
    assert world.city.closed["K-1"]["outcome"] == "RELEASE_REFUSED"


async def test_without_an_answer_only_a_rule_that_needs_none_can_release(world):
    paid_before(world)
    trace_only = rule("NB-M03", "RELEASE", ["ACCOUNT_CHECK", "TRACE"])
    await ask_for_release(world, trace_only, {"status": "NONE"})
    assert len(world.city.sent("RELEASE_FREEZE")) == 1


async def test_a_rejected_release_closes_the_case_and_is_not_repeated(world):
    paid_before(world)
    await ask_for_release(world, needs_statement())
    await world.answers("RELEASE_FREEZE", {"status": "REJECTED", "reason": "EVIDENCE_MISSING"})
    assert len(world.city.sent("RELEASE_FREEZE")) == 1
    assert world.city.closed["K-1"]["outcome"] == "RELEASE_REFUSED"


async def test_a_freeze_on_another_persons_account_is_refused_at_once(world):
    await world.start(needs_statement())
    world.city.open_account("NB-7")
    await world.writes("Release the money on NB-1", "NB-7")
    assert world.city.closed["K-1"]["outcome"] == "RELEASE_REFUSED"
    assert "NB-1" not in world.city.closed["K-1"]["message_to_caller"]
