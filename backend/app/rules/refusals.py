"""What a bank's refusal changes about the next freeze request.

A refused request is never repeated unchanged. The bank's answer beats our reading of its rules.
"""

from dataclasses import dataclass
from typing import Any

from app.db.models import RulePolicyRow

WANTS_MORE_EVIDENCE = {"EVIDENCE_MISSING", "OVER_LIMIT", "POLICE_REPORT_REQUIRED"}


@dataclass(frozen=True)
class Refusal:
    reason: str
    request: dict[str, Any]


def allowed_policies(
    policies: list[RulePolicyRow], refusals: list[Refusal], amount: int, *, has_police_report: bool
) -> list[RulePolicyRow]:
    """Leave out the rules that the bank just told us don't work for this account."""
    unusable = {
        refusal.request["basis"]
        for refusal in refusals
        if refusal.reason == "BASIS_INVALID"
        or (
            refusal.reason == "POLICE_REPORT_REQUIRED"
            and not has_police_report
            and amount >= refusal.request["amount"]
        )
    }
    return [policy for policy in policies if policy.basis not in unusable]


def needs_approval(policies: list[RulePolicyRow], refusals: list[Refusal], amount: int) -> bool:
    """Over the limit at a bank that doesn't allow splitting: only an approval can help."""
    if any(policy.may_split for policy in policies):
        return False
    return any(
        refusal.reason == "OVER_LIMIT" and amount >= refusal.request["amount"]
        for refusal in refusals
    )


def next_request(
    request: dict[str, Any], refusals: list[Refusal], other_evidence: list[str]
) -> dict[str, Any] | None:
    """Adapt a request to earlier refusals. None means that asking again is pointless."""
    reasons = {refusal.reason for refusal in refusals}
    if "DUPLICATE_REQUEST" in reasons:
        return None
    if reasons & WANTS_MORE_EVIDENCE:
        evidence = list(dict.fromkeys([*request["evidence"], *other_evidence]))
        request = {**request, "evidence": evidence}
    refused = [refusal for refusal in refusals if _same(refusal.request, request)]
    if not refused:
        return request
    if any(refusal.reason == "WRONG_CHANNEL" for refusal in refused):
        other_channel = _switch_channel(request)
        if not any(_same(refusal.request, other_channel) for refusal in refusals):
            return other_channel
    return None


def _switch_channel(request: dict[str, Any]) -> dict[str, Any]:
    if "channel" in request:
        return {name: value for name, value in request.items() if name != "channel"}
    return {**request, "channel": "NIGHT"}


def _same(one: dict[str, Any], other: dict[str, Any]) -> bool:
    fields = ("amount", "basis", "channel")
    return all(one.get(field) == other.get(field) for field in fields) and set(
        one["evidence"]
    ) == set(other["evidence"])
