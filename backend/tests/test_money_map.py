"""The money map draws every hop, and its totals add up."""

import pytest

from tests.city import World, rule
from tests.portal import open_portal
from tests.test_missing_transfer import Reader


@pytest.fixture
async def world(database):
    world = World(database, Reader())
    await world.start(rule("DW-C11", "FREEZE", ["TRACE"]), rule("NB-M03", "FREEZE", ["TRACE"]))
    for account in ("BC-1001", "NB-5005", "DW-3003"):
        world.city.open_account(account)
    world.city.open_account("SK-7007", "MERCHANT")
    world.city.pay("TX-1", "2027-01-01T23:01", 30000, "BC-1001", "NB-5005")
    return world


async def read_map(world, database, who):
    [case] = await world.cases()
    async with open_portal(database) as portal:
        await portal.sign_in(who)
        return await portal.read(f"/cases/{case.id}/money-map")


async def test_every_hop_is_drawn_and_other_banks_stay_hidden(world, database):
    world.city.pay("TX-2", "2027-01-01T23:03", 18000, "NB-5005", "DW-3003")
    world.city.pay("TX-3", "2027-01-01T23:04", 2000, "NB-5005", "SK-7007")
    world.city.pay("TX-4", "2027-01-01T23:05", 50000, "DW-3003", "CASH")
    await world.writes("My money was stolen", "BC-1001", ref="TX-1")
    map = await read_map(world, database, "NEON")

    nodes = {node["id"]: node for node in map["nodes"]}
    drawn = [
        (nodes[e["from"]]["label"], nodes[e["to"]]["label"], e["stolen_part"]) for e in map["edges"]
    ]
    assert drawn == [
        ("BC-••01", "NB-5005", 30000),
        ("NB-5005", "DW-••03", 18000),
        ("NB-5005", "SK-••07", 2000),
        ("DW-••03", "Cash", 18000),  # 50,000 Tk was taken out, but only 18,000 of it was stolen.
    ]
    assert {node["label"]: node["role"] for node in map["nodes"]} == {
        "BC-••01": "VICTIM", "NB-5005": "RECEIVER", "DW-••03": "PASS_THROUGH",
        "SK-••07": "MERCHANT", "Cash": "CASH",
    }  # fmt: skip
    assert map["totals"] == {
        "stolen": 30000, "frozen": 0, "cashed_out": 18000, "at_merchants": 2000,
        "not_frozen": 10000,
    }  # fmt: skip
    for hidden in ("BC-1001", "DW-3003", "SK-7007"):
        assert hidden not in str(map)


async def test_a_temporary_freeze_counts_as_frozen(world, database):
    world.city.pay("TX-2", "2027-01-01T23:03", 20000, "NB-5005", "CASH")
    await world.writes("My money was stolen", "BC-1001", ref="TX-1")
    assert world.city.sent("REQUEST_FREEZE")
    accepted = {"status": "ACCEPTED", "freeze_id": "FZ-1", "kind": "TEMPORARY"}
    await world.answers("REQUEST_FREEZE", accepted)
    map = await read_map(world, database, "ADMIN")
    assert map["totals"] == {
        "stolen": 30000, "frozen": 10000, "cashed_out": 20000, "at_merchants": 0, "not_frozen": 0,
    }  # fmt: skip
