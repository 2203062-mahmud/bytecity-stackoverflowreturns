"""What the pages need from the portal: whole freezes, true totals, and notices with dates."""

from datetime import date

import pytest

from app.db.models import Notice
from app.engine.questions import answer_from_documents
from tests.city import World, rule
from tests.portal import open_portal
from tests.test_missing_transfer import Reader

CLOSED = {"title": "Early closing", "body": "Branches close early on Thursday."}


@pytest.fixture
async def world(database):
    world = World(database, Reader())
    await world.start(rule("DW-C11", "FREEZE", ["TRACE"]))
    world.city.open_account("DW-3003")
    world.city.pay("TX-1", "2027-01-01T23:01", 30000, "BC-1001", "DW-3003")
    world.city.pay("TX-2", "2027-01-01T23:02", 20000, "DW-3003", "CASH")
    return world


async def test_a_case_shows_its_freezes_as_the_list_of_freezes_does(world, database):
    await world.writes("My money was stolen", "BC-1001", ref="TX-1")
    accepted = {
        "status": "ACCEPTED", "freeze_id": "FZ-1", "kind": "TEMPORARY",
        "expires_at": "2027-01-01T23:48:00+06:00",
    }  # fmt: skip
    await world.answers("REQUEST_FREEZE", accepted)
    [case] = await world.cases()
    async with open_portal(database) as portal:
        await portal.sign_in("DOEL")
        [freeze] = (await portal.read(f"/cases/{case.id}"))["freezes"]
        assert (freeze["case_id"], freeze["bank"]) == (str(case.id), "DOEL")
        assert freeze["needs"] == ["POLICE_REPORT"]
        assert freeze["expires_at"]
        assert (await portal.read("/freezes"))["items"] == [freeze]


async def test_the_overview_counts_unsure_cases_and_cash(world, database):
    world.city.pay("TX-3", "2027-01-01T23:03", 5000, "BC-1002", "CASH")
    await world.writes("My money was stolen", "BC-1001", ref="TX-1")
    await world.writes("My money was stolen", "BC-1002", ref="TX-3", name="Karim")
    world.city.open_account("DW-4004")  # The money stays here, so nothing is clear.
    world.city.pay("TX-4", "2027-01-01T23:04", 7000, "BC-1003", "DW-4004")
    await world.writes("My money was stolen", "BC-1003", ref="TX-4", name="Mina")
    async with open_portal(database) as portal:
        await portal.sign_in("ADMIN")
        overview = await portal.read("/admin/overview")
        unsure = await portal.read("/cases?attention=UNSURE")
    assert overview["money"]["cashed_out"] == 25000
    assert unsure["total"] == 1
    assert overview["cases"]["unsure"] == 1


async def test_notices_keep_their_dates_and_come_in_pages(database):
    async with open_portal(database) as portal:
        await portal.sign_in("NEON")
        days = {"starts_on": "2027-01-04", "ends_on": "2027-01-08"}
        added = await portal.client.post("/api/notices", json=CLOSED | days)
        assert added.status_code == 201
        assert (added.json()["starts_on"], added.json()["ends_on"]) == tuple(days.values())

        path = f"/api/notices/{added.json()['notice_id']}"
        later = {"starts_on": None, "ends_on": "2027-01-09"}
        changed = (await portal.client.put(path, json=CLOSED | later)).json()
        assert (changed["starts_on"], changed["ends_on"]) == (None, "2027-01-09")
        assert changed["updated_at_real"] > added.json()["updated_at_real"]

        await portal.client.post("/api/notices", json=CLOSED | {"title": "Newest"})
        listed = await portal.read("/notices?limit=1")
        assert (listed["total"], listed["limit"], listed["offset"]) == (2, 1, 0)
        assert [notice["title"] for notice in listed["items"]] == ["Newest"]

        for wrong in ({"ends_on": "Thursday"}, {"starts_on": "2027-01-09", "ends_on": "2027-01-08"},
                      {"title": " "}):  # fmt: skip
            refused = await portal.client.post("/api/notices", json=CLOSED | wrong)
            assert refused.status_code == 400


@pytest.mark.parametrize(
    ("starts_on", "ends_on", "is_used"),
    [
        (None, None, True),
        (date(2027, 1, 1), date(2027, 1, 1), True),
        (None, date(2026, 12, 31), False),
        (date(2027, 1, 2), None, False),
    ],
)
async def test_an_answer_uses_a_notice_only_on_its_days(
    world, database, starts_on, ends_on, is_used
):
    async with database.sessions.begin() as session:
        officer = world.run_id  # Any id will do.
        session.add(
            Notice(bank="NEON", starts_on=starts_on, ends_on=ends_on, updated_by=officer, **CLOSED)
        )
    question = {"bank": "NEON", "text": "When do branches close on Thursday?"}
    answer = await answer_from_documents(world.services, world.run_id, question, "ENGLISH")
    assert ("close early" in answer) is is_used
