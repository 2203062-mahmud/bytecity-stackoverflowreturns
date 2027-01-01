from datetime import datetime, timedelta
from types import SimpleNamespace

from app.investigate.combined import adding_up
from app.investigate.theft_picture import trail_signals, victim_signals

STOLEN_AT = datetime.fromisoformat("2027-01-01T22:51+06:00")
THEFT = SimpleNamespace(ref="TX-1", at=STOLEN_AT, amount=85000, to_account="NB-2")
QUIET_MONTHS = [{"month": "2026-12", "in": 20000, "out": 10000, "count": 4}]


def flow(account: str, minutes: int, received: int, left: int, sent_on=()) -> SimpleNamespace:
    arrived = STOLEN_AT + timedelta(minutes=minutes)
    return SimpleNamespace(
        account_id=account, arrived_at=arrived, received=received, left=left, sent_on=list(sent_on)
    )


def cash(minutes: int, amount: int) -> dict:
    at = (STOLEN_AT + timedelta(minutes=minutes)).isoformat()
    return {"at": at, "stolen_part": amount, "to_account": "CASH", "to_bank": "CASH"}


def row(ref: str, at: str, amount: int, other: str, **fields) -> dict:
    return {
        "ref": ref, "at": f"2027-01-01T{at}:00+06:00", "dir": "OUT", "amount": amount,
        "other": other, **fields,
    }  # fmt: skip


def names(signals) -> set[str]:
    return {signal.name for signal in signals}


def test_money_spread_and_cashed_out_within_minutes_looks_like_theft():
    flows = [
        flow("NB-2", 0, 85000, 0, [cash(12, 30000)]),
        flow("DW-5", 5, 55000, 55000),
    ]
    assert names(trail_signals(flows, STOLEN_AT)) == {"MONEY_SPREAD", "CASHED_OUT_FAST"}


def test_money_that_stayed_in_one_account_looks_ordinary():
    signals = trail_signals([flow("NB-2", 0, 85000, 85000)], STOLEN_AT)
    assert names(signals) == {"MONEY_STILL_THERE"}


def test_money_moved_on_hours_later_is_not_a_quick_spread():
    flows = [flow("NB-2", 0, 85000, 0), flow("DW-5", 300, 85000, 85000)]
    assert names(trail_signals(flows, STOLEN_AT)) == set()


def test_victim_sim_change_and_unusual_spending_to_a_stranger():
    account = {"sim_changed": "2027-01-01T18:00+06:00", "monthly": QUIET_MONTHS}
    transfers = [row("TX-1", "22:51", 85000, "NB-2"), row("TX-0", "09:00", 500, "DW-1")]
    assert names(victim_signals(account, transfers, [THEFT])) == {
        "VICTIM_SIM_CHANGED",
        "VICTIM_SENT_MORE_THAN_USUAL",
        "VICTIM_NEW_RECIPIENTS",
    }


def test_victim_who_paid_the_receiver_before_may_have_made_an_ordinary_payment():
    account = {"monthly": [{"month": "2026-12", "in": 90000, "out": 80000, "count": 4}]}
    transfers = [row("TX-1", "22:51", 85000, "NB-2"), row("TX-0", "09:00", 500, "NB-2")]
    assert names(victim_signals(account, transfers, [THEFT])) == {"VICTIM_PAID_BEFORE"}


def test_a_bank_that_hides_recipients_gives_no_recipient_signal():
    transfers = [{"ref": "TX-1", "at": "2027-01-01T22:51:00+06:00", "dir": "OUT", "amount": 85000}]
    assert names(victim_signals({}, transfers, [THEFT])) == set()


def test_payments_in_one_burst_that_add_up_to_the_claim():
    payments = [
        row("TX-1", "22:51", 50000, "NB-2"),
        row("TX-2", "22:55", 35000, "DW-5"),
        row("TX-3", "22:58", 7000, "DW-6"),
    ]
    found = adding_up(payments, {85000}, timedelta(minutes=15))
    assert [[part["ref"] for part in parts] for parts in found] == [["TX-1", "TX-2"]]


def test_a_close_total_counts_but_the_exact_one_comes_first():
    payments = [
        row("TX-1", "22:51", 50000, "NB-2"),
        row("TX-2", "22:53", 35000, "DW-5"),
        row("TX-3", "22:54", 33000, "DW-6"),
    ]
    found = adding_up(payments, {85000}, timedelta(minutes=15))
    assert [[part["ref"] for part in parts] for parts in found] == [
        ["TX-1", "TX-2"],
        ["TX-1", "TX-3"],
    ]


def test_payments_hours_apart_are_not_one_theft():
    payments = [row("TX-1", "10:00", 50000, "NB-2"), row("TX-2", "22:55", 35000, "DW-5")]
    assert adding_up(payments, {85000}, timedelta(minutes=15)) == []
