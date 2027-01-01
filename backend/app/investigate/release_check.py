"""Was this money frozen by mistake? Owning the account is never enough to release it."""

from dataclasses import dataclass
from datetime import datetime, timedelta

from app.db.models import RulePolicyRow
from app.investigate.signals import (
    BUSY_BY_NATURE,
    AccountFacts,
    signals_for,
    suspicious_count,
)
from app.llm.contract import CallerAnswerReading, ClaimStatus, RequiredEvidence

SAME_NIGHT = timedelta(hours=12)
RECENT = timedelta(days=7)


@dataclass(frozen=True)
class ReleaseDecision:
    release: bool
    reason: str
    unsure: bool = False


def find_frozen_payment(amount: int, traces: list[str], transfers: list[dict]) -> dict | None:
    """The payment behind a freeze. An earlier shift's freeze names only its amount."""
    incoming = sorted((t for t in transfers if t["dir"] == "IN"), key=_time, reverse=True)
    traced = [t for t in incoming if t["ref"] in traces]
    if traced:
        return traced[0]
    fitting = [t for t in incoming if t["amount"] == amount]
    fitting = [t for t in fitting if _time(fitting[0]) - _time(t) <= RECENT]
    if len({t.get("other") for t in fitting}) != 1:
        return None  # None fits, or payments from different senders do. We don't guess.
    return fitting[0]


def earlier_payments(payment: dict, transfers: list[dict]) -> list[dict]:
    """What the same sender paid before that night."""
    if payment.get("other") in {None, "CASH"}:
        return []
    return [
        t
        for t in transfers
        if t["dir"] == "IN"
        and t.get("other") == payment["other"]
        and _time(t) < _time(payment) - SAME_NIGHT
    ]


def weigh_release(
    rule: RulePolicyRow,
    payment: dict,
    facts: AccountFacts,
    reading: CallerAnswerReading | None,
) -> ReleaseDecision:
    """`reading` compares the caller's answer with the records. None means there is no answer."""
    earlier = earlier_payments(payment, facts.transfers)
    about_sender = {payment["ref"], *(t["ref"] for t in earlier)}
    if _claims(reading, ClaimStatus.CONTRADICTED) & about_sender:
        return ReleaseDecision(False, "The caller's explanation disagrees with the bank's records")

    confirmed = bool(_claims(reading, ClaimStatus.SUPPORTED) & about_sender)
    if RequiredEvidence.STATEMENT in rule.required_evidence and not confirmed:
        why = "The records don't confirm" if reading else "The caller didn't explain"
        return ReleaseDecision(False, f"{why} where the money came from", unsure=True)

    if earlier:
        reason = f"The same sender paid this account {len(earlier)} times before that night"
    elif _is_normal_business(facts):
        reason = "The payment is in line with this business account's own past months"
    else:
        reason = "Nothing in the account's past supports this payment: its sender is new"
        return ReleaseDecision(False, reason, unsure=confirmed)
    return ReleaseDecision(True, reason, unsure=not confirmed)


def _is_normal_business(facts: AccountFacts) -> bool:
    signals = signals_for(facts)
    return (
        facts.account_type in BUSY_BY_NATURE
        and any(signal.name == "IN_LINE_WITH_PAST" for signal in signals)
        and suspicious_count(signals) < 2
    )


def _claims(reading: CallerAnswerReading | None, status: ClaimStatus) -> set[str]:
    claims = reading.claims if reading else []
    return {id for claim in claims if claim.status is status for id in claim.record_ids}


def _time(transfer: dict) -> datetime:
    return datetime.fromisoformat(transfer["at"])
