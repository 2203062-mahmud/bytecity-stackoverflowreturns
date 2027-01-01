"""A police report counts whenever it arrives, and a refused confirmation is not the end."""

from datetime import timedelta

import pytest

from app.db.models import Run, SeenFile
from app.engine import files
from app.engine.deadlines import work_on_due_cases
from app.rules.text import without_nul
from tests.city import NOW, World, rule

TEMPORARY = {"status": "ACCEPTED", "freeze_id": "FZ-1", "kind": "TEMPORARY"}
NEEDS_REPORT = {"status": "REJECTED", "reason": "POLICE_REPORT_REQUIRED"}


@pytest.fixture
async def world(database) -> World:
    world = World(database)
    world.city.open_account("BC-1")
    world.city.open_account("NB-2", sim_changed="2027-01-01T10:00:00+06:00")
    await world.start(rule("NB-C14", "FREEZE", ["TRACE"], kind="TEMPORARY"))
    return world


async def has_file(world: World, text: str) -> None:
    case = (await world.cases())[0]
    transfers, amounts = files.facts_from_text(text)
    async with world.database.sessions.begin() as session:
        session.add(
            SeenFile(
                run_id=case.run_id, id="F-1", case_id=case.id, name="gd.pdf", text=text,
                kind="OTHER", amounts=amounts, transfers=transfers, accounts=[],
                matches_records=False,
            )
        )  # fmt: skip


@pytest.mark.parametrize(
    ("text", "adopted"),
    [
        ("Police station, GD no 12: TX-1, 50,000 Tk", "F-1"),
        ("থানা জিডি: TX-1, 50,000", "F-1"),
        ("Police station, GD no 12: TX-999, 50,000 Tk", None),
        ("A receipt for TX-1, 50,000 Tk", None),
    ],
)
async def test_a_report_is_used_only_if_it_describes_this_theft(world, text, adopted):
    world.city.pay("TX-1", "2027-01-01T23:01", 50000, "BC-1", "NB-2")
    await world.writes("My money is gone", "BC-1", ref="TX-1")
    await has_file(world, text)
    await files.adopt_police_report(world.services, (await world.cases())[0].id)
    assert (await world.cases())[0].police_report_id == adopted


async def test_a_refused_confirmation_asks_for_the_report_and_keeps_the_freeze(world):
    world.city.pay("TX-1", "2027-01-01T23:01", 9000, "BC-1", "NB-2")
    await world.writes("My money is gone", "BC-1", ref="TX-1")
    await world.answers("REQUEST_FREEZE", TEMPORARY)
    await world.answers("CONFIRM_FREEZE", NEEDS_REPORT)
    assert "POLICE_REPORT" in [a["info"] for a in world.city.sent("ASK_CALLER")]
    assert len(world.city.sent("CONFIRM_FREEZE")) == 1

    async with world.database.sessions.begin() as session:
        (await session.get_one(Run, world.run_id)).clock_at = NOW + timedelta(minutes=12)
    await work_on_due_cases(world.services, world.run_id)
    assert len(world.city.sent("REQUEST_FREEZE")) == 2  # Renewed

    await has_file(world, "Police station, GD no 12: TX-1, 9,000 Tk")
    await world.answers("REQUEST_FREEZE", {**TEMPORARY, "renewed": True})
    confirmations = world.city.sent("CONFIRM_FREEZE")
    assert len(confirmations) == 2
    assert "F-1" in confirmations[1]["evidence"]


def test_a_character_that_the_database_refuses_is_removed():
    assert without_nul("GD\x00 12") == "GD 12"
