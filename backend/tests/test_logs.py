"""A search of the logs finds no victim's phone number, even when something fails."""

import logging

import pytest
from sqlalchemy import select, text

from app.db.models import Event
from app.engine.dispatcher import Dispatcher
from app.logs import set_up_logs
from app.phones import PHONE, mask_phones
from tests.city import NOW, World
from tests.portal import open_portal
from tests.test_missing_transfer import Reader

STORY = "My money was stolen, call 01712345678 or +880 1812-345678 or ০১৯১২৩৪৫৬৭৮"
PARTS = ("1712345678", "1812-345678", "৯১২৩৪৫৬৭৮")


@pytest.mark.parametrize(
    "phone",
    ["01712345678", "+880 1712-345678", "+8801712345678", "০১৭১২৩৪৫৬৭৮", "01712-345678",
     "017 1234 5678", "01XXX-345678", "01712XXXXXX", "1712345678", "0171234567"],
)  # fmt: skip
def test_phone_numbers_are_found_however_people_write_them(phone):
    assert mask_phones(f"call {phone}, please") == "call [phone number], please"


@pytest.mark.parametrize(
    "text",
    ["TX-7043816", "2027-01-01T23:10:00+06:00", "2027-01-01 17:10:00,123", "01-01-2027",
     "85,000 Tk at 11:01", "1a59c906-04da-521d-bda7-7f71b9f9e01c", "BC-1029", "100000 Tk"],
)  # fmt: skip
def test_ids_times_and_amounts_stay(text):
    assert not PHONE.search(text)


def no_phone_in(text: str) -> bool:
    return not any(part in text for part in PARTS)


async def test_a_failure_while_saving_a_message_hides_the_phone(database, caplog):
    set_up_logs()
    caplog.set_level(logging.INFO)
    world = World(database, Reader())
    await world.start()
    world.city.open_account("DW-3")
    world.city.pay("TX-1", "2027-01-01T23:01", 30000, "BC-1", "DW-3")
    payload = {
        "run_id": "R-1", "at": NOW.isoformat(), "id": "MSG-1", "bank": "BCB", "text": STORY,
        "transfer_ref": "TX-1", "attachments": [],
        "customer": {"id": "C-1", "name": "Rahima", "accounts": ["BC-1"]},
    }  # fmt: skip
    async with database.sessions.begin() as session:
        await session.execute(text("ALTER TABLE case_messages ADD CONSTRAINT broken CHECK (false)"))
        session.add(Event(run_id=world.run_id, n=1, kind="MESSAGE", at=NOW, payload=payload))
    async with database.sessions() as session:
        event = await session.scalar(select(Event))
    await Dispatcher(world.services)._process(event)
    logging.getLogger("app").error("The caller wrote: %s", STORY)

    async with database.sessions() as session:
        error = await session.scalar(select(Event.error))
    assert "IntegrityError" in caplog.text and "IntegrityError" in error
    assert no_phone_in(caplog.text) and no_phone_in(error)


async def test_a_failed_request_hides_the_phone(database, caplog):
    world = World(database)
    await world.start()
    async with open_portal(database) as portal:
        async with database.sessions.begin() as session:
            await session.execute(text("ALTER TABLE events ADD CONSTRAINT broken CHECK (false)"))
        event = {"run_id": "R-1", "n": 9, "kind": "MESSAGE", "at": NOW.isoformat(), "text": STORY}
        key = {"Authorization": "Bearer city-key"}
        response = await portal.client.post("/events", json=event, headers=key)
    assert response.status_code == 500
    assert "IntegrityError" in caplog.text
    assert no_phone_in(caplog.text)
