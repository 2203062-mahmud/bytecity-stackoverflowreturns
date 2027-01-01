from datetime import datetime

from app.investigate.ledger import Hop, trace

THEFT = Hop("TX-1", datetime.fromisoformat("2027-01-01T22:51+06:00"), 20000, 20000, "NB-2", "NEON")


def out(ref: str, at: str, amount: int, other: str) -> dict:
    return {
        "ref": ref, "at": f"2027-01-01T{at}:00+06:00", "dir": "OUT", "amount": amount,
        "other": other, "other_bank": "CASH" if other == "CASH" else "DOEL",
    }  # fmt: skip


def test_stolen_money_never_grows_when_it_is_split():
    split = [out("TX-2", "22:53", 15000, "DW-1"), out("TX-3", "22:54", 15000, "CASH")]
    holdings = trace([THEFT], {"NB-2": split})
    assert holdings["NB-2"].received == 20000
    assert holdings["NB-2"].left_here == 0
    assert holdings["DW-1"].left_here == 15000
    assert [(hop.ref, hop.stolen_part) for hop in holdings["NB-2"].hops] == [
        ("TX-2", 15000), ("TX-3", 5000),
    ]  # fmt: skip


def test_an_earlier_outgoing_transfer_is_not_treated_as_stolen():
    holdings = trace([THEFT], {"NB-2": [out("TX-0", "20:00", 5000, "DW-9")]})
    assert "DW-9" not in holdings
    assert holdings["NB-2"].left_here == 20000


def test_split_money_that_comes_together_again_is_followed_onwards():
    """Half goes straight to DW-5, and half through DW-6. Then DW-5 pays everything out."""
    holdings = trace(
        [THEFT],
        {
            "NB-2": [out("TX-2", "22:53", 10000, "DW-5"), out("TX-3", "22:54", 10000, "DW-6")],
            "DW-6": [out("TX-4", "22:56", 10000, "DW-5")],
            "DW-5": [out("TX-5", "22:58", 20000, "CASH")],
        },
    )
    assert holdings["DW-5"].received == 20000
    assert sum(holding.left_here for holding in holdings.values()) == 0


def test_two_thefts_of_one_case_are_followed_together():
    second = Hop(
        "TX-9", datetime.fromisoformat("2027-01-01T22:52+06:00"), 5000, 5000, "DW-7", "DOEL"
    )
    holdings = trace([THEFT, second], {})
    assert {id: h.left_here for id, h in holdings.items()} == {"NB-2": 20000, "DW-7": 5000}


def test_two_victims_do_not_both_lose_the_same_money():
    """Two times 20,000 arrives and 20,000 leaves. The other case already counts that payment."""
    gone = {"NB-2": [out("TX-2", "22:53", 20000, "CASH")]}
    assert trace([THEFT], gone)["NB-2"].left_here == 0
    assert trace([THEFT], gone, claimed={"TX-2": 20000})["NB-2"].left_here == 20000


def test_frozen_money_does_not_leave_with_a_later_payment():
    """The owner pays 20,000 of other money. Following it would freeze an innocent account."""
    paid = {"NB-2": [out("TX-2", "23:20", 20000, "DW-1")]}
    holdings = trace([THEFT], paid, frozen={"NB-2": 20000})
    assert holdings["NB-2"].left_here == 20000
    assert "DW-1" not in holdings
