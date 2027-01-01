"""What the models see when they weigh an account: facts from the bank's records, never a guess."""

import re
from datetime import datetime

from app.investigate.signals import AccountFacts
from app.llm.contract import AccountReviewInput, EvidenceItem, Signal, SignalDirection

QUIET_DAYS = 60
MAX_TRANSFERS_SINCE = 12
MAX_TRANSFERS_BEFORE = 12
PHONE_NUMBER = re.compile(r"[0০][1১][\dX-]{8,}")


def build_review_input(
    report: str,
    bank: str,
    facts: AccountFacts,
    signals: list[Signal],
    traces: list[str],
    statements: dict[str, str],
) -> AccountReviewInput:
    """`traces` brought the stolen money. `statements` are the caller's own words, by id."""
    since = [t for t in facts.transfers if _time(t) >= facts.arrived_at]
    before = [t for t in facts.transfers if _time(t) < facts.arrived_at]
    return AccountReviewInput(
        account_id=facts.account_id,
        account_type=facts.account_type,
        bank=bank,
        stolen_amount_received=facts.stolen_received,
        report_summary=report,
        signals=[*signals, *_sender_signals(since, before, traces), *_quiet_signals(facts, before)],
        evidence=[
            EvidenceItem(id=facts.account_id, description=_describe_account(facts, before)),
            *_describe_transfers(since, before, traces),
            *_describe_statements(statements),
        ],
        unknown_facts=_unknown_facts(facts),
    )


# Signals that only the models weigh. Code never freezes on these.


def _sender_signals(since: list[dict], before: list[dict], traces: list[str]) -> list[Signal]:
    """Has this account dealt with the sender of the stolen money before?"""
    earlier_contacts = {t.get("other") for t in before}
    for transfer in since:
        if transfer["ref"] not in traces or transfer["dir"] != "IN":
            continue
        if transfer.get("dealt_before") or transfer.get("other") in earlier_contacts - {None}:
            return [
                Signal(
                    name="KNOWN_SENDER",
                    direction=SignalDirection.INNOCENT,
                    detail="The account has dealt with this sender before",
                )
            ]
        return [
            Signal(
                name="NEW_SENDER",
                direction=SignalDirection.SUSPICIOUS,
                detail="The account had never dealt with this sender before",
            )
        ]
    return []


def _quiet_signals(facts: AccountFacts, before: list[dict]) -> list[Signal]:
    if not before:
        return []
    quiet_days = (facts.arrived_at - max(_time(t) for t in before)).days
    if quiet_days < QUIET_DAYS:
        return []
    return [
        Signal(
            name="QUIET_BEFORE",
            direction=SignalDirection.SUSPICIOUS,
            detail=f"The account had no transfers for {quiet_days} days before this money came",
        )
    ]


# Evidence, each with an id that the models can cite


def _describe_account(facts: AccountFacts, before: list[dict]) -> str:
    months = "; ".join(
        f"{m['month']}: {m['in']} Tk in, {m['out']} Tk out, {m['count']} transfers"
        for m in facts.monthly
    )
    largest = max((t["amount"] for t in before if t["dir"] == "IN"), default=None)
    parts = [f"{facts.account_type} account, opened {facts.opened or 'on an unknown date'}"]
    if months:
        parts.append(f"Months: {months}")
    if largest is not None:
        parts.append(f"Largest earlier payment received: {largest} Tk")
    return ". ".join(parts)


def _describe_transfers(
    since: list[dict], before: list[dict], traces: list[str]
) -> list[EvidenceItem]:
    """The bank lists the newest first. The models read them in the order they happened."""
    shown = since[-MAX_TRANSFERS_SINCE:] + before[:MAX_TRANSFERS_BEFORE]
    earlier_contacts = {t.get("other") for t in before}
    return [
        EvidenceItem(
            id=t["ref"], description=_describe_transfer(t, t["ref"] in traces, earlier_contacts)
        )
        for t in reversed(shown)
    ]


def _describe_transfer(transfer: dict, is_stolen: bool, earlier_contacts: set) -> str:
    other = transfer.get("other")
    direction = "received from" if transfer["dir"] == "IN" else "sent to"
    if other == "CASH":
        who = "cash"
    elif transfer.get("dealt_before") or other in earlier_contacts - {None}:
        who = f"{other or 'an account'} (dealt with before)"
    else:
        who = f"{other or 'an account'} (first time)"
    memo = f", memo: {transfer['memo']}" if transfer.get("memo") else ""
    stolen = ", THE TRACED STOLEN MONEY" if is_stolen else ""
    when = _time(transfer).strftime("%Y-%m-%d %H:%M")
    return f"{when}: {transfer['amount']} Tk {direction} {who}{memo}{stolen}"


def _describe_statements(statements: dict[str, str]) -> list[EvidenceItem]:
    return [
        EvidenceItem(
            id=id, description=f"The caller explains: {PHONE_NUMBER.sub('[phone number]', text)}"
        )
        for id, text in statements.items()
    ]


def _unknown_facts(facts: AccountFacts) -> list[str]:
    if facts.view == "FULL":
        return []
    return ["This bank shares only tonight's transfers, without names, notes, phone or SIM changes"]


def _time(transfer: dict) -> datetime:
    return datetime.fromisoformat(transfer["at"])
