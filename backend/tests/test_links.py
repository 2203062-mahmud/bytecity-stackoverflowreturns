"""Cases are linked by a criminal account, never by an honest one."""

from tests.city import World, rule
from tests.portal import open_portal
from tests.test_missing_transfer import Reader


async def test_victims_of_one_criminal_account_are_linked_and_a_shop_links_nobody(database):
    world = World(database, Reader())
    await world.start(rule("DW-C11", "FREEZE", ["TRACE"]))
    for account in ("BC-1001", "BC-1002", "SK-9001", "SK-9002", "DW-3003"):
        world.city.open_account(account)
    world.city.open_account("BC-7007", "MERCHANT")
    thefts = [("BC-1001", "DW-3003"), ("SK-9001", "DW-3003"), ("BC-1002", "BC-7007"),
              ("SK-9002", "BC-7007")]  # fmt: skip
    for n, (victim, receiver) in enumerate(thefts, 1):
        world.city.pay(f"TX-{n}", f"2027-01-01T23:0{n}", 20000, victim, receiver)
        await world.writes("My money was stolen", victim, ref=f"TX-{n}", name=f"Caller {n}")

    first, second, *shoppers = await world.cases()
    async with open_portal(database) as portal:
        await portal.sign_in("ADMIN")
        linked = await portal.read(f"/cases/{first.id}/links")
        assert [(i["city_case_id"], i["account"]) for i in linked["items"]] == [("K-2", "DW-3003")]
        for shopper in shoppers:
            assert (await portal.read(f"/cases/{shopper.id}/links"))["items"] == []
        rows = (await portal.read("/cases"))["items"]
        counts = {row["city_case_id"]: row["linked_cases"] for row in rows}
        assert counts == {"K-1": 1, "K-2": 1, "K-3": 0, "K-4": 0}

        await portal.sign_in("BCB")  # The other victim's bank is none of its business.
        hidden = await portal.read(f"/cases/{first.id}/links")
        assert hidden == {"items": [], "hidden_count": 1}
