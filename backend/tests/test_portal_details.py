"""What the pages need from the portal: whole freezes, true totals, solved failures and notices."""

from datetime import date, datetime, timedelta

import pytest

from app.city.errors import CityError, OutcomeUnknownError
from app.db.models import Document, Event, Notice, Run
from app.engine.dispatcher import HANDLERS, Dispatcher
from app.engine.questions import answer_from_documents
from app.engine.recover import recover_run
from tests.city import NOW, World, rule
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


async def test_the_timeline_runs_in_city_time_from_the_message_to_the_close(world, database):
    await world.writes("My money was stolen", "BC-1001", ref="TX-1")
    await world.answers("REQUEST_FREEZE", {"status": "ACCEPTED", "freeze_id": "FZ-1"})
    async with database.sessions.begin() as session:  # A later event corrects the clock.
        run = await session.get_one(Run, world.run_id)
        run.clock_at += timedelta(seconds=30)
    [case] = await world.cases()
    async with open_portal(database) as portal:
        await portal.sign_in("ADMIN")
        steps = (await portal.read(f"/cases/{case.id}/timeline"))["items"]
        detail = await portal.read(f"/cases/{case.id}")
    kinds = [step["type"] for step in steps]
    assert (kinds[0], kinds[-1]) == ("MESSAGE", "CLOSE")
    assert {"ACTION", "DECISION"} <= set(kinds)
    assert [step["seq"] for step in steps] == list(range(1, len(steps) + 1))
    for step in steps:
        assert step["at"].endswith("+06:00")
        assert abs(datetime.fromisoformat(step["at"]) - NOW) < timedelta(minutes=5)
    decided = {step["decision_id"]: step["at"] for step in steps if step["decision_id"]}
    assert {one["decision_id"]: one["at"] for one in detail["decisions"]} == decided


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
        assert added.json()["updated_by"] == "NEON"  # The officer's name, not an id.

        path = f"/api/notices/{added.json()['notice_id']}"
        later = {"starts_on": None, "ends_on": "2027-01-09"}
        changed = (await portal.client.put(path, json=CLOSED | later)).json()
        assert (changed["starts_on"], changed["ends_on"]) == (None, "2027-01-09")
        assert changed["updated_at_real"] > added.json()["updated_at_real"]

        await portal.client.post("/api/notices", json=CLOSED | {"title": "Newest"})
        listed = await portal.read("/notices?limit=1")
        assert (listed["total"], listed["limit"], listed["offset"]) == (2, 1, 0)
        assert [notice["title"] for notice in listed["items"]] == ["Newest"]
        assert listed["items"][0]["updated_by"] == "NEON"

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


def fail_first(world, kind: str, error: Exception) -> None:
    """The first action of this kind fails on its way."""
    start_action = world.city.start_action

    async def start(run, case, action, **options):
        answer = await start_action(run, case, action, **options)
        if action["type"] == kind and len(world.city.sent(kind)) == 1:
            raise error
        return answer

    world.city.start_action = start


async def failures_and_banks(database) -> tuple[list[dict], dict[str, dict]]:
    async with open_portal(database) as portal:
        await portal.sign_in("ADMIN")
        failures = (await portal.read("/admin/failures"))["items"]
        overview = await portal.read("/admin/overview")
    assert overview["failures"] == len(failures)
    return failures, {row["bank"]: row for row in overview["banks"]}


async def test_a_lost_answer_stays_a_failure_and_shows_how_it_was_solved(world, database):
    fail_first(world, "REQUEST_FREEZE", OutcomeUnknownError("no answer"))
    await world.writes("My money was stolen", "BC-1001", ref="TX-1")
    [failure], banks = await failures_and_banks(database)
    assert (failure["type"], failure["bank"]) == ("BANK_TIMEOUT", "DOEL")
    assert (failure["recovered"], failure["recovery"]) == (False, None)
    assert abs(datetime.fromisoformat(failure["at"]) - NOW) < timedelta(hours=1)  # City time.
    assert banks["DOEL"]["last_error_at"] == failure["at"]
    assert banks["NEON"]["last_error_at"] is None
    assert [bank for bank, row in banks.items() if row["cases"]] == ["BCB", "DOEL"]

    await recover_run(world.services, world.run_id)
    [request] = world.city.sent("REQUEST_FREEZE")
    received = {name: request[name] for name in ("account_id", "amount", "basis")}
    accepted = {"status": "ACCEPTED", "freeze_id": "FZ-1", "sent_at": NOW.isoformat()}
    await world.answers("LIST_REQUESTS", {"requests": [received | accepted]})
    [failure], _ = await failures_and_banks(database)
    assert failure["summary"] == "REQUEST_FREEZE ended as UNKNOWN"
    assert failure["recovery"] == "Found in the bank's list of freeze requests"
    assert failure["recovered"]


async def test_a_refused_request_is_solved_once_the_same_request_works(world, database):
    fail_first(world, "ASK_CALLER", CityError(503, "BANK_UNAVAILABLE", "Try again later"))
    await world.writes("My money was stolen", "BC-1001", ref="TX-1")
    [failure], _ = await failures_and_banks(database)
    assert (failure["type"], failure["recovered"]) == ("ACTION_REJECTED", False)

    from app.city.rate_limit import Priority
    from app.engine.theft import _send_action

    [case] = await world.cases()
    await _send_action(world.services, case, world.city.sent("ASK_CALLER")[0], Priority.NORMAL)
    await world.answers("ASK_CALLER", {"status": "AVAILABLE", "text": "…", "evidence_id": "ST-1"})
    [failure], _ = await failures_and_banks(database)
    assert (failure["recovered"], failure["recovery"]) == (True, "A later request worked")


@pytest.mark.parametrize("bad_attempts", [1, 3])
async def test_an_event_that_worked_on_a_retry_is_solved(
    world, database, monkeypatch, bad_attempts
):
    attempts = []

    async def handler(services, event) -> None:
        attempts.append(event.n)
        if len(attempts) <= bad_attempts:
            raise ValueError("broken")

    async def no_wait(seconds) -> None:
        pass

    monkeypatch.setitem(HANDLERS, "FLAKY", handler)
    monkeypatch.setattr("app.engine.dispatcher.asyncio.sleep", no_wait)
    async with database.sessions.begin() as session:
        event = Event(run_id=world.run_id, n=900, kind="FLAKY", at=NOW, payload={"bank": "SKY"})
        session.add(event)
    await Dispatcher(world.services)._process(event)
    [failure], banks = await failures_and_banks(database)
    assert failure["summary"] == "ValueError: broken"
    assert failure["recovery"] == ("Worked on attempt 2" if bad_attempts == 1 else None)
    assert failure["recovered"] is (bad_attempts == 1)
    assert banks["SKY"]["last_error_at"] == failure["at"] == NOW.isoformat()


def document(world, id: str, issuer: str, **fields) -> Document:
    return Document(
        run_id=world.run_id, id=id, issuer=issuer, title=f"Title of {id}",
        issued=date(2026, 1, 1), effective=date(2026, 1, 1), format="TEXT", text="Rules.", **fields,
    )  # fmt: skip


async def test_a_document_says_the_same_about_itself_as_the_list(world, database):
    async with database.sessions.begin() as session:
        session.add(document(world, "NB-C1", "NEON"))
        session.add(document(world, "NB-C2", "NEON", replaces="NB-C1"))
        session.add(document(world, "XX-C9", "FAKE"))
    async with open_portal(database) as portal:
        await portal.sign_in("NEON")
        listed = (await portal.read("/documents"))["items"]
        for item in listed:
            assert await portal.read(f"/documents/{item['id']}") == item | {"body": "Rules."}
        in_force = (await portal.read("/documents?in_force=true&q=nb-c"))["items"]
        assert (await portal.client.get("/api/documents/NB-C404")).status_code == 404
    assert {item["id"]: item["why_not"] for item in listed} == {
        "NB-C1": "REPLACED", "NB-C2": None, "XX-C9": "UNKNOWN_ISSUER",
    }  # fmt: skip
    assert [item["id"] for item in in_force] == ["NB-C2"]


async def test_a_decision_names_its_rule_and_the_innocent_explanation(world, database):
    async with database.sessions.begin() as session:
        session.add(document(world, "DW-C11", "DOEL"))
    await world.writes("My money was stolen", "BC-1001", ref="TX-1")
    [case] = await world.cases()
    async with open_portal(database) as portal:
        await portal.sign_in("DOEL")
        [decision] = (await portal.read(f"/cases/{case.id}"))["decisions"]
    assert decision["documents"] == [{"id": "DW-C11", "title": "Title of DW-C11"}]
    assert decision["innocent_explanation"] == "None found that fits the records"
    assert "Innocent explanation" not in decision["reason"]
