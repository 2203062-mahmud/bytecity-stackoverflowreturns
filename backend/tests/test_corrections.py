"""An officer's correction is used in later, similar cases, and shown there."""

import pytest

from app.llm.contract import Verdict
from tests.city import World, rule
from tests.portal import open_portal
from tests.test_missing_transfer import Reader

WHY = "She receives rent from many tenants. Call 01712345678"


class Models(Reader):
    """Unsure about every account, like the stand-in. Remembers what it was asked."""

    def __init__(self):
        self.asked = []

    async def review_account(self, account):
        self.asked.append(account)
        return await super().review_account(account)


@pytest.fixture
async def world(database):
    world = World(database, Models())
    await world.start(rule("DW-C11", "FREEZE", ["TRACE"]))
    for account in ("DW-3003", "DW-4004"):
        world.city.open_account(account)
    world.city.open_account("DW-8008", "AGENT")
    return world


async def steal(world, n: int, receiver: str, *, cashed_out: int = 0) -> None:
    world.city.pay(f"TX-{n}", "2027-01-01T23:01", 30000, f"BC-{n}", receiver)
    if cashed_out:
        world.city.pay(f"TX-9{n}", "2027-01-01T23:02", cashed_out, receiver, "CASH")
    await world.writes("My money was stolen", f"BC-{n}", ref=f"TX-{n}", name=f"Caller {n}")


async def correct(world, database, verdict: str, *, officer: str = "DOEL") -> None:
    case = (await world.cases())[0]
    async with open_portal(database) as portal:
        await portal.sign_in(officer)
        [decision, *_] = (await portal.read(f"/cases/{case.id}"))["decisions"]
        body = {"decision_id": decision["decision_id"], "correct_verdict": verdict, "reason": WHY}
        path = f"/api/cases/{case.id}/corrections"
        assert (await portal.client.post(path, json=body)).status_code == 201


async def decision_in(database, case, who: str) -> dict:
    async with open_portal(database) as portal:
        await portal.sign_in(who)
        return (await portal.read(f"/cases/{case.id}"))["decisions"][-1]


async def test_a_similar_account_is_judged_with_the_correction(world, database):
    await steal(world, 1, "DW-3003")
    await correct(world, database, "INNOCENT")
    world.services.llm.asked.clear()
    await steal(world, 2, "DW-4004")

    [given] = world.services.llm.asked[-1].corrections
    assert given.verdict is Verdict.INNOCENT
    assert given.reason == "She receives rent from many tenants. Call [phone number]"
    later = (await world.cases())[1]
    decision = await decision_in(database, later, "DOEL")
    assert decision["corrections_used"] == [f"Correction by Doel Wallet in K-1: INNOCENT. {WHY}"]
    assert "correction of an earlier decision was taken into account" in decision["reason"]
    # The caller's bank learns that it was used, but not what the other bank's officer wrote.
    assert (await decision_in(database, later, "BCB"))["corrections_used"] == [
        "Correction by Doel Wallet"
    ]


async def test_another_kind_of_account_is_judged_without_it(world, database):
    await steal(world, 1, "DW-3003")
    await correct(world, database, "INNOCENT")
    world.services.llm.asked.clear()
    await steal(world, 2, "DW-8008")
    assert all(account.corrections == [] for account in world.services.llm.asked)


async def test_the_banks_own_officer_settles_a_doubt_about_the_same_account(world, database):
    await steal(world, 1, "DW-3003")
    assert len(world.city.sent("REQUEST_FREEZE")) == 1  # In doubt, we would rather be early.
    await correct(world, database, "INNOCENT")
    await steal(world, 2, "DW-3003")
    assert len(world.city.sent("REQUEST_FREEZE")) == 1


async def test_another_banks_officer_only_informs_the_models(world, database):
    await steal(world, 1, "DW-3003")
    await correct(world, database, "INNOCENT", officer="BCB")
    await steal(world, 2, "DW-3003")
    assert world.services.llm.asked[-1].corrections
    assert len(world.city.sent("REQUEST_FREEZE")) == 2


async def test_a_wrong_correction_is_refused(world, database):
    await steal(world, 1, "DW-3003")
    [case] = await world.cases()
    async with open_portal(database) as portal:
        await portal.sign_in("DOEL")
        [decision, *_] = (await portal.read(f"/cases/{case.id}"))["decisions"]
        path = f"/api/cases/{case.id}/corrections"
        for change in ({"correct_verdict": "MAYBE"}, {"reason": "  "}, {"decision_id": "x"}):
            body = {"decision_id": decision["decision_id"], "correct_verdict": "INNOCENT",
                    "reason": WHY} | change  # fmt: skip
            assert (await portal.client.post(path, json=body)).status_code == 400
