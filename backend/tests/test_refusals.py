"""What we do after a bank refuses a freeze request, or asks for an approval."""

import pytest

from app.rules.refusals import Refusal, allowed_policies, next_request
from tests.city import World, rule

REQUEST = {"account_id": "BC-2", "amount": 90000, "basis": "BC-M04", "evidence": ["TX-1"]}


def small():
    return rule("BC-M04", "FREEZE", ["TRACE"], amount_up_to=100000, one_request_per_case=True)


def refused(reason: str, **changes) -> Refusal:
    return Refusal(reason, {**REQUEST, **changes})


def test_a_refused_request_is_never_repeated_unchanged():
    assert next_request(REQUEST, [refused("BASIS_INVALID")], []) is None
    smaller = {**REQUEST, "amount": 50000}
    assert next_request(smaller, [refused("INSUFFICIENT_BALANCE")], []) == smaller


def test_missing_evidence_is_added_once_we_have_it():
    refusals = [refused("EVIDENCE_MISSING")]
    assert next_request(REQUEST, refusals, []) is None
    assert next_request(REQUEST, refusals, ["ST-1"])["evidence"] == ["TX-1", "ST-1"]


def test_a_wrong_channel_is_switched_only_once():
    other = next_request(REQUEST, [refused("WRONG_CHANNEL")], [])
    assert other == {**REQUEST, "channel": "NIGHT"}
    both = [refused("WRONG_CHANNEL"), refused("WRONG_CHANNEL", channel="NIGHT")]
    assert next_request(REQUEST, both, []) is None


def test_a_duplicate_ends_the_requests_for_an_account():
    other = {**REQUEST, "amount": 10}
    assert next_request(other, [refused("DUPLICATE_REQUEST")], []) is None


def test_a_rule_that_the_bank_rejects_is_not_used_again():
    policies = [rule("NB-M03", "FREEZE", ["TRACE"]), rule("NB-C14", "FREEZE", ["TRACE"])]
    invalid = [refused("BASIS_INVALID", basis="NB-M03")]
    left = allowed_policies(policies, invalid, 90000, has_police_report=False)
    assert [policy.basis for policy in left] == ["NB-C14"]
    needs_report = [refused("POLICE_REPORT_REQUIRED", basis="NB-M03")]
    assert len(allowed_policies(policies, needs_report, 90000, has_police_report=False)) == 1
    assert len(allowed_policies(policies, needs_report, 90000, has_police_report=True)) == 2


@pytest.fixture
async def theft(database):
    """Money went to BC-2, and a part of it has already been taken out."""
    world = World(database)
    world.city.open_account("BC-1")
    world.city.open_account("BC-2", sim_changed="2027-01-01T10:00:00+06:00")
    return world


async def steal(world: World, amount: int, *rules) -> None:
    await world.start(*rules)
    world.city.pay("TX-1", "2027-01-01T23:01", amount, "BC-1", "BC-2")
    await world.writes("My money is gone", "BC-1", ref="TX-1")


async def test_a_large_freeze_waits_for_an_approval_and_then_uses_it(theft):
    large = rule(
        "BC-M04", "FREEZE", ["TRACE", "APPROVAL"], amount_above=100000, one_request_per_case=True
    )
    await steal(theft, 150000, small(), large)
    assert theft.city.sent("REQUEST_FREEZE") == []
    assert len(theft.city.sent("ESCALATE")) == 1
    await theft.answers("ASK_CALLER", {"status": "NONE"})
    assert len(theft.city.sent("ESCALATE")) == 1  # Nothing is asked twice while it is open.

    await theft.answers("ESCALATE", {"status": "APPROVED", "evidence_id": "AP-1"})
    [request] = theft.city.sent("REQUEST_FREEZE")
    assert request["amount"] == 150000
    assert "AP-1" in request["evidence"]

    await theft.answers(
        "REQUEST_FREEZE", {"status": "ACCEPTED", "freeze_id": "FZ-1", "kind": "PERMANENT"}
    )
    assert theft.city.closed["K-1"]["outcome"] == "RECOVERED"


async def test_a_refused_approval_is_not_asked_for_again(theft):
    await steal(theft, 150000, rule("BC-M04", "FREEZE", ["TRACE", "APPROVAL"]))
    await theft.answers("ESCALATE", {"status": "REFUSED", "reason": "…"})
    await theft.answers("ASK_CALLER", {"status": "NONE"})
    assert len(theft.city.sent("ESCALATE")) == 1
    assert theft.city.sent("REQUEST_FREEZE") == []


async def test_over_the_limit_asks_for_an_approval_even_if_we_misread_the_rule(theft):
    await steal(theft, 150000, rule("BC-M04", "FREEZE", ["TRACE"]))
    await theft.answers("REQUEST_FREEZE", {"status": "REJECTED", "reason": "OVER_LIMIT"})
    assert len(theft.city.sent("REQUEST_FREEZE")) == 1
    await theft.answers("ESCALATE", {"status": "APPROVED", "evidence_id": "AP-1"})
    assert "AP-1" in theft.city.sent("REQUEST_FREEZE")[1]["evidence"]


async def test_a_refused_freeze_is_sent_again_only_with_something_new(theft):
    await steal(theft, 90000, small())
    await theft.answers("REQUEST_FREEZE", {"status": "REJECTED", "reason": "EVIDENCE_MISSING"})
    # The account check was not in the rule, but we hold it, so it is worth a try.
    assert theft.city.sent("REQUEST_FREEZE")[1]["evidence"] == ["TX-1", "BC-2"]
    await theft.answers("REQUEST_FREEZE", {"status": "REJECTED", "reason": "EVIDENCE_MISSING"})
    assert len(theft.city.sent("REQUEST_FREEZE")) == 2
    statement = {"status": "AVAILABLE", "evidence_id": "ST-1", "text": "They called me"}
    await theft.answers("ASK_CALLER", statement)
    assert theft.city.sent("REQUEST_FREEZE")[2]["evidence"] == ["TX-1", "BC-2", "ST-1"]


async def test_with_too_little_balance_we_freeze_what_is_there(theft):
    await steal(theft, 90000, small())
    earlier = {"freeze_id": "FZ-0", "amount": 10000, "status": "ACTIVE"}
    theft.city.accounts["BC-2"] |= {"balance": 50000, "freezes": [earlier]}
    await theft.answers("REQUEST_FREEZE", {"status": "REJECTED", "reason": "INSUFFICIENT_BALANCE"})
    assert theft.city.sent("REQUEST_FREEZE")[1]["amount"] == 40000
