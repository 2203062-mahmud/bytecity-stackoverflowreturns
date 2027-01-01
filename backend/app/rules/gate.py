"""The last check before a freeze, confirmation or release is sent."""

from dataclasses import dataclass
from datetime import datetime, time

from app.db.models import ChannelRuleRow, RulePolicyRow
from app.llm.contract import RequiredEvidence, RuleAction


@dataclass(frozen=True)
class FreezePlan:
    basis: str
    amount: int
    evidence: list[str]
    channel: str | None
    kind: str | None
    duration_minutes: int | None
    needs_approval: bool
    reason: str


@dataclass(frozen=True)
class GateRefusal:
    reason: str


def plan_freeze(
    *,
    amount: int,
    policies: list[RulePolicyRow],
    channels: list[ChannelRuleRow],
    city_now: datetime,
    traces: list[str],
    account_checked: bool,
    statement_id: str | None,
    police_report_id: str | None,
    approval_id: str | None,
    already_requested: bool,
    pending_amount: int,
    traced_left: int,
) -> FreezePlan | GateRefusal:
    if amount <= 0 or amount > traced_left:
        return GateRefusal("The amount is above the stolen money still in the account")
    if already_requested and not any(p.may_split for p in policies):
        return GateRefusal("A freeze request for this account is already open or done")
    if already_requested and any(p.one_request_per_case for p in policies):
        return GateRefusal("This bank allows one freeze request per account in a case")
    if pending_amount + amount > traced_left:
        return GateRefusal("Pending requests already cover the stolen money")

    usable = [
        policy
        for policy in policies
        if policy.action == RuleAction.FREEZE and _amount_fits(policy, amount)
    ]
    if not usable:
        return GateRefusal("No freeze rule in force covers this amount")

    # Prefer a permanent rule whose evidence we already have.
    usable.sort(key=lambda p: (p.kind == "TEMPORARY", p.amount_above or 0))
    chosen = None
    missing: list[str] = []
    for policy in usable:
        gap = _missing(policy, traces, account_checked, statement_id, police_report_id, approval_id)
        if not gap:
            chosen = policy
            break
        missing = gap
    if chosen is None:
        return GateRefusal("Missing evidence: " + ", ".join(missing))

    send_amount = amount
    if chosen.max_per_request:
        send_amount = min(send_amount, chosen.max_per_request)
    evidence = _evidence(
        chosen, traces, statement_id, police_report_id, approval_id, account_checked
    )
    channel = _channel(channels, city_now.timetz().replace(tzinfo=None))
    return FreezePlan(
        basis=chosen.basis,
        amount=send_amount,
        evidence=evidence,
        channel=channel,
        kind=chosen.kind,
        duration_minutes=chosen.duration_minutes,
        needs_approval=RequiredEvidence.APPROVAL in chosen.required_evidence and not approval_id,
        reason=f"Freeze {send_amount} Tk under {chosen.basis}",
    )


def plan_confirm(
    *,
    amount: int,
    policies: list[RulePolicyRow],
    traces: list[str],
    account_id: str,
    account_checked: bool,
    statement_id: str | None,
    police_report_id: str | None,
    approval_id: str | None,
) -> FreezePlan | GateRefusal:
    """Choose the rule and evidence for confirming a freeze that is under review."""
    usable = [
        policy
        for policy in policies
        if policy.action in {RuleAction.CONFIRM, RuleAction.FREEZE} and _amount_fits(policy, amount)
    ]
    confirm = [policy for policy in usable if policy.action == RuleAction.CONFIRM]
    usable = confirm or [policy for policy in usable if policy.action == RuleAction.FREEZE]
    if not usable:
        return GateRefusal("No confirm rule in force covers this amount")

    usable.sort(key=lambda p: (p.kind == "TEMPORARY", p.amount_above or 0))
    chosen = None
    missing: list[str] = []
    for policy in usable:
        gap = _missing(policy, traces, account_checked, statement_id, police_report_id, approval_id)
        if not gap:
            chosen = policy
            break
        missing = gap
    if chosen is None:
        return GateRefusal("Missing evidence: " + ", ".join(missing))

    evidence = _evidence(
        chosen, traces, statement_id, police_report_id, approval_id, account_checked
    )
    if RequiredEvidence.ACCOUNT_CHECK in chosen.required_evidence and account_id not in evidence:
        evidence.append(account_id)
    return FreezePlan(
        basis=chosen.basis,
        amount=amount,
        evidence=evidence,
        channel=None,
        kind=chosen.kind,
        duration_minutes=chosen.duration_minutes,
        needs_approval=False,
        reason=f"Confirm {amount} Tk under {chosen.basis}",
    )


def split_amounts(amount: int, policies: list[RulePolicyRow]) -> list[int]:
    limits = [p.max_per_request for p in policies if p.action == RuleAction.FREEZE and p.may_split]
    limit = min(limits) if limits else None
    if not limit or amount <= limit:
        return [amount]
    parts = []
    left = amount
    while left > 0:
        part = min(limit, left)
        parts.append(part)
        left -= part
    return parts


def _amount_fits(policy: RulePolicyRow, amount: int) -> bool:
    if policy.amount_above is not None and amount <= policy.amount_above:
        return False
    if policy.amount_up_to is not None and amount > policy.amount_up_to:
        return False
    return True


def _missing(
    policy: RulePolicyRow,
    traces: list[str],
    account_checked: bool,
    statement_id: str | None,
    police_report_id: str | None,
    approval_id: str | None,
) -> list[str]:
    missing = []
    needed = set(policy.required_evidence)
    if RequiredEvidence.TRACE in needed and not traces:
        missing.append("TRACE")
    if RequiredEvidence.ACCOUNT_CHECK in needed and not account_checked:
        missing.append("ACCOUNT_CHECK")
    if RequiredEvidence.STATEMENT in needed and not statement_id:
        missing.append("STATEMENT")
    if RequiredEvidence.POLICE_REPORT in needed and not police_report_id:
        missing.append("POLICE_REPORT")
    if RequiredEvidence.APPROVAL in needed and not approval_id:
        missing.append("APPROVAL")
    return missing


def _evidence(
    policy: RulePolicyRow,
    traces: list[str],
    statement_id: str | None,
    police_report_id: str | None,
    approval_id: str | None,
    account_checked: bool,
) -> list[str]:
    evidence = list(traces)
    needed = set(policy.required_evidence)
    if RequiredEvidence.STATEMENT in needed and statement_id:
        evidence.append(statement_id)
    if RequiredEvidence.POLICE_REPORT in needed and police_report_id:
        evidence.append(police_report_id)
    if RequiredEvidence.APPROVAL in needed and approval_id:
        evidence.append(approval_id)
    if RequiredEvidence.ACCOUNT_CHECK in needed and account_checked:
        # The account id is added by the caller, who knows which account this is.
        pass
    return evidence


def _channel(rules: list[ChannelRuleRow], now: time) -> str | None:
    for rule in rules:
        if rule.from_time <= rule.until_time:
            active = rule.from_time <= now < rule.until_time
        else:
            active = now >= rule.from_time or now < rule.until_time
        if active:
            return rule.channel
    return None
