from datetime import UTC, datetime

from app.investigate.ledger import share_remaining, trace

ARRIVED = datetime(2027, 1, 1, 22, 51, tzinfo=UTC)


def test_stolen_money_never_grows_when_it_is_split():
    holdings = trace(
        "NB-2",
        "NEON",
        20000,
        ARRIVED,
        "TX-1",
        {
            "NB-2": [
                {
                    "ref": "TX-2",
                    "at": "2027-01-01T22:53:00+00:00",
                    "dir": "OUT",
                    "amount": 15000,
                    "other": "DW-1",
                    "other_bank": "DOEL",
                },
                {
                    "ref": "TX-3",
                    "at": "2027-01-01T22:54:00+00:00",
                    "dir": "OUT",
                    "amount": 15000,
                    "other": "CASH",
                    "other_bank": "CASH",
                },
            ]
        },
    )
    assert holdings["NB-2"].received == 20000
    assert holdings["DW-1"].received == 15000
    assert holdings["NB-2"].left_here == 0
    assert holdings["DW-1"].left_here == 15000


def test_an_earlier_outgoing_transfer_is_not_treated_as_stolen():
    holdings = trace(
        "NB-2",
        "NEON",
        20000,
        ARRIVED,
        "TX-1",
        {
            "NB-2": [
                {
                    "ref": "TX-0",
                    "at": "2027-01-01T20:00:00+00:00",
                    "dir": "OUT",
                    "amount": 5000,
                    "other": "DW-9",
                    "other_bank": "DOEL",
                }
            ]
        },
    )
    assert "DW-9" not in holdings
    assert holdings["NB-2"].left_here == 20000


def test_two_victims_share_what_is_still_on_the_account():
    outgoing = [
        {
            "ref": "TX-9",
            "at": "2027-01-01T23:00:00+00:00",
            "dir": "OUT",
            "amount": 40000,
            "other": "CASH",
            "other_bank": "CASH",
        }
    ]
    later = datetime(2027, 1, 1, 22, 55, tzinfo=UTC)
    first_left = share_remaining(ARRIVED, 30000, [(later, 30000)], outgoing)
    second_left = share_remaining(later, 30000, [(ARRIVED, 30000)], outgoing)
    assert first_left == 0
    assert second_left == 20000
