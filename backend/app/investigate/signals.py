"""Signals that an account is involved. One signal never proves anything."""

from dataclasses import dataclass
from datetime import datetime, timedelta

from app.llm.contract import Signal, SignalDirection


@dataclass(frozen=True)
class AccountFacts:
    account_id: str
    account_type: str
    view: str
    monthly: list[dict]
    transfers: list[dict]
    stolen_received: int
    arrived_at: datetime
    phone: str | None = None
    sim_changed: str | None = None
    opened: str | None = None
    other_phones: frozenset[str] = frozenset()
    victim_accounts: frozenset[str] = frozenset()


def signals_for(facts: AccountFacts) -> list[Signal]:
    found: list[Signal] = []
    after = [
        t
        for t in facts.transfers
        if t["dir"] == "OUT" and datetime.fromisoformat(t["at"]) >= facts.arrived_at
    ]
    left = sum(t["amount"] for t in after)
    if facts.stolen_received and left >= facts.stolen_received * 0.5:
        found.append(
            Signal(
                name="FAST_PASS_THROUGH",
                direction=SignalDirection.SUSPICIOUS,
                detail=f"{left} Tk left after {facts.stolen_received} Tk of stolen money arrived",
            )
        )
    elif facts.stolen_received and left == 0:
        found.append(
            Signal(
                name="MONEY_STAYED",
                direction=SignalDirection.INNOCENT,
                detail="The stolen money is still in the account",
            )
        )

    earlier_from_victim = [
        t
        for t in facts.transfers
        if t["dir"] == "IN"
        and t.get("other") in facts.victim_accounts
        and datetime.fromisoformat(t["at"]) < facts.arrived_at
    ]
    arrived = [
        t
        for t in facts.transfers
        if t["dir"] == "IN" and datetime.fromisoformat(t["at"]) == facts.arrived_at
    ]
    first_payment = any(t.get("dealt_before") is False for t in arrived) or (
        facts.victim_accounts and not earlier_from_victim and facts.view == "FULL"
    )
    if first_payment:
        found.append(
            Signal(
                name="FIRST_PAYMENT",
                direction=SignalDirection.SUSPICIOUS,
                detail="This is the first payment from the victim's account",
            )
        )

    tonight = facts.arrived_at - timedelta(hours=12)
    earlier_contacts = {
        t.get("other") for t in facts.transfers if datetime.fromisoformat(t["at"]) < tonight
    }
    newcomers = {
        t.get("other") or t["ref"]
        for t in facts.transfers
        if t["dir"] == "IN"
        and datetime.fromisoformat(t["at"]) >= tonight
        and t.get("other") != "CASH"
        and not t.get("dealt_before")
        and (t.get("other") is None or t["other"] not in earlier_contacts)
    }
    if len(newcomers) >= 3:
        found.append(
            Signal(
                name="SEVERAL_NEW_SENDERS",
                direction=SignalDirection.SUSPICIOUS,
                detail="Several first-time senders paid this account tonight",
            )
        )

    past = [m for m in facts.monthly if m["month"] < facts.arrived_at.strftime("%Y-%m")]
    if past:
        usual = sum(m["in"] for m in past) / len(past)
        this_month = next(
            (m["in"] for m in facts.monthly if m["month"] == facts.arrived_at.strftime("%Y-%m")), 0
        )
        if usual and (this_month >= usual * 3 or facts.stolen_received >= usual * 2):
            found.append(
                Signal(
                    name="ABOVE_OWN_PAST",
                    direction=SignalDirection.SUSPICIOUS,
                    detail="Tonight is far above this account's own past months",
                )
            )
        elif usual and facts.stolen_received <= usual:
            found.append(
                Signal(
                    name="IN_LINE_WITH_PAST",
                    direction=SignalDirection.INNOCENT,
                    detail="The amount is in line with this account's own past months",
                )
            )

    if facts.account_type == "BUSINESS" and past and left < facts.stolen_received * 0.5:
        found.append(
            Signal(
                name="BUSINESS_KEPT_PAYMENT",
                direction=SignalDirection.INNOCENT,
                detail="A business account kept the payment, as a sale would",
            )
        )

    if facts.sim_changed:
        changed = datetime.fromisoformat(facts.sim_changed)
        if facts.arrived_at - changed <= timedelta(hours=72):
            found.append(
                Signal(
                    name="RECENT_SIM_CHANGE",
                    direction=SignalDirection.SUSPICIOUS,
                    detail="The SIM was changed in the last 72 hours",
                )
            )

    if facts.phone and facts.phone in facts.other_phones:
        found.append(
            Signal(
                name="SHARED_PHONE",
                direction=SignalDirection.SUSPICIOUS,
                detail="This phone is also on another account on the trail",
            )
        )
    return found


def suspicious_count(signals: list[Signal]) -> int:
    return sum(1 for signal in signals if signal.direction == SignalDirection.SUSPICIOUS)


def innocent_explanation(signals: list[Signal], account_type: str) -> str | None:
    names = {signal.name for signal in signals if signal.direction == SignalDirection.INNOCENT}
    if "BUSINESS_KEPT_PAYMENT" in names or account_type == "MERCHANT":
        return "The payment looks like a sale to an honest business"
    if "MONEY_STAYED" in names and "IN_LINE_WITH_PAST" in names:
        return "The money stayed, and the amount fits this account's own past"
    return None
