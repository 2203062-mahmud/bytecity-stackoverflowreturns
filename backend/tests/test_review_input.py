"""What the models are told about an account."""

from datetime import datetime

from app.investigate.review_input import build_review_input
from app.investigate.signals import AccountFacts, signals_for

ARRIVED = datetime.fromisoformat("2027-01-01T22:51:00+06:00")


def transfer(ref: str, at: str, direction: str, amount: int, other: str | None, **more) -> dict:
    return {"ref": ref, "at": f"{at}:00+06:00", "dir": direction, "amount": amount,
            "other": other, "other_bank": "NEON", "memo": "", **more}  # fmt: skip


STOLEN = transfer("TX-9", "2027-01-01T22:51", "IN", 20000, "NB-1")


def facts(transfers: list[dict], view: str = "FULL") -> AccountFacts:
    return AccountFacts(
        account_id="NB-2",
        account_type="STUDENT",
        view=view,
        monthly=[{"month": "2026-08", "in": 5000, "out": 4900, "count": 2}],
        transfers=transfers,
        stolen_received=20000,
        arrived_at=ARRIVED,
        phone="01XXX-000000",
        opened="2023-08-22",
    )


def review_input(account: AccountFacts, statements: dict[str, str] | None = None):
    return build_review_input(
        "Money was stolen.", "NEON", account, signals_for(account), ["TX-9"], statements or {}
    )


def names(account: AccountFacts) -> set[str]:
    return {signal.name for signal in review_input(account).signals}


def test_a_first_time_sender_after_a_long_quiet_time_is_pointed_out():
    account = facts([STOLEN, transfer("TX-1", "2026-08-07T15:03", "IN", 5000, "CASH")])
    assert {"NEW_SENDER", "QUIET_BEFORE"} <= names(account)


def test_a_known_sender_speaks_for_the_account():
    account = facts([STOLEN, transfer("TX-1", "2026-12-20T15:03", "OUT", 500, "NB-1")])
    assert "KNOWN_SENDER" in names(account)
    assert not {"NEW_SENDER", "QUIET_BEFORE"} & names(account)


def test_an_unconnected_bank_says_only_whether_they_dealt_before():
    known = transfer("TX-9", "2027-01-01T22:51", "IN", 20000, None, dealt_before=True)
    new = transfer("TX-9", "2027-01-01T22:51", "IN", 20000, None, dealt_before=False)
    assert "KNOWN_SENDER" in names(facts([known], view="LIMITED"))
    assert "NEW_SENDER" in names(facts([new], view="LIMITED"))
    assert review_input(facts([new], view="LIMITED")).unknown_facts


def test_evidence_is_in_time_order_marks_the_stolen_money_and_has_no_phone():
    account = facts(
        [
            transfer("TX-10", "2027-01-01T23:26", "OUT", 20000, "CASH"),
            STOLEN,
            transfer("TX-1", "2026-08-07T15:03", "IN", 5000, "CASH"),
        ]
    )
    given = review_input(account)
    assert [item.id for item in given.evidence] == ["NB-2", "TX-1", "TX-9", "TX-10"]
    marked = [item.id for item in given.evidence if "STOLEN" in item.description]
    assert marked == ["TX-9"]
    assert "01XXX" not in given.model_dump_json()


def test_the_callers_explanation_is_evidence_without_phone_numbers():
    statements = {"ST-1": "01712345678 theke phone korse, 30000 taka nise"}
    item = review_input(facts([STOLEN]), statements).evidence[-1]
    assert item.id == "ST-1"
    assert "30000 taka" in item.description
    assert "01712345678" not in item.description


def test_regular_senders_are_not_counted_as_new():
    tonight = [transfer(f"TX-{n}", "2027-01-01T22:00", "IN", 500, f"NB-{n}") for n in (3, 4, 5)]
    before = [transfer(f"TX-1{n}", "2026-12-01T12:00", "IN", 500, f"NB-{n}") for n in (3, 4, 5)]
    assert "SEVERAL_NEW_SENDERS" in names(facts([STOLEN, *tonight]))
    assert "SEVERAL_NEW_SENDERS" not in names(facts([STOLEN, *tonight, *before]))
