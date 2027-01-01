"""Freezes the stolen money in an account, renews temporary freezes and makes them permanent."""

import sys
from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select

from app.city.rate_limit import Priority
from app.db.models import Case, Decision, Freeze, MoneyFlow, RulePolicyRow, SeenAccount
from app.engine.action_log import (
    actions_of,
    answer_status,
    approval_for,
    is_open,
    may_escalate,
    refusals_of,
)
from app.engine.clock import RENEW_BEFORE
from app.engine.handlers import Services
from app.engine.judgement import Judgement
from app.engine.lookups import city_time
from app.engine.sending import ask, escalate, send_action, watch
from app.rules.gate import FreezePlan, GateRefusal, plan_freeze, split_amounts
from app.rules.load import channels_for, policies_for
from app.rules.refusals import Refusal, allowed_policies, needs_approval, next_request

CONFIRM_WITHOUT_REPORT = 25000  # Above this, making a freeze permanent needs a police report.


async def act_on(
    services: Services, case: Case, flow: MoneyFlow, judgement: Judgement, city_now: datetime
) -> None:
    """Freeze the traced money if the judgement and the bank's rules allow it."""
    if not judgement.freeze:
        await watch(services, case, flow.account_id)  # An honest-looking account can still empty.
        await record_decision(services, case, flow, judgement)
        return

    policies = await policies_for(services, case.run_id, flow.bank)
    channels = await channels_for(services, case.run_id, flow.bank)
    refusals = await refusals_of(services, case.id, "REQUEST_FREEZE", account_id=flow.account_id)
    covered = await covered_amount(services, case.id, flow.account_id)
    remaining = flow.left - covered
    if any(refusal.reason == "INSUFFICIENT_BALANCE" for refusal in refusals):
        remaining = min(remaining, await _unfrozen_balance(services, case, flow.account_id))
    if remaining <= 0 or await _takes_no_more(services, case.id, flow.account_id):
        return
    already = covered > 0
    for part in split_amounts(remaining, policies):
        approval = await approval_for(services, case.id, flow.account_id, part)
        rules = allowed_policies(
            policies, refusals, part, has_police_report=bool(case.police_report_id)
        )
        if not approval and needs_approval(policies, refusals, part):
            plan = GateRefusal("Missing evidence: APPROVAL")
        else:
            plan = plan_freeze(
                amount=part,
                policies=rules,
                channels=channels,
                city_now=city_now,
                traces=list(flow.traces),
                account_checked=True,
                statement_id=case.statement_id,
                police_report_id=case.police_report_id,
                approval_id=approval,
                already_requested=already,
                pending_amount=covered,
                traced_left=flow.left,
            )
        if isinstance(plan, GateRefusal):
            await ask_for_missing(services, case, flow.account_id, flow.traces, part, plan)
            if any(refusal.reason == "POLICE_REPORT_REQUIRED" for refusal in refusals):
                await ask(services, case, "POLICE_REPORT")
            await record_decision(
                services, case, flow, judgement, outcome=f"Not frozen: {plan.reason}"
            )
            continue
        request = _freeze_request(case, flow, plan, policies, refusals, approval)
        if request is None:
            reasons = ", ".join(dict.fromkeys(refusal.reason for refusal in refusals))
            outcome = f"Not frozen: the bank already refused this request ({reasons})"
            await record_decision(services, case, flow, judgement, outcome=outcome)
            continue
        await record_decision(
            services,
            case,
            flow,
            judgement,
            outcome=plan.reason,
            basis=plan.basis,
            amount=plan.amount,
        )
        await send_action(services, case, request, Priority.FREEZE)
        if plan.kind == "TEMPORARY" and plan.amount > CONFIRM_WITHOUT_REPORT:
            await ask(services, case, "POLICE_REPORT")  # It often comes late.
        already = True


def _freeze_request(
    case: Case,
    flow: MoneyFlow,
    plan: FreezePlan,
    policies: list[RulePolicyRow],
    refusals: list[Refusal],
    approval: str | None,
) -> dict | None:
    """The request to send, or None when the bank already refused all we could ask."""
    evidence = list(plan.evidence)
    if any("ACCOUNT_CHECK" in p.required_evidence for p in policies):
        evidence.append(flow.account_id)
    request = {
        "type": "REQUEST_FREEZE",
        "account_id": flow.account_id,
        "amount": plan.amount,
        "basis": plan.basis,
        "evidence": list(dict.fromkeys(evidence)),
    }
    if plan.channel:
        request["channel"] = plan.channel
    held = [flow.account_id, case.statement_id, case.police_report_id, approval]
    return next_request(request, refusals, [item for item in held if item])


async def ask_for_missing(
    services: Services,
    case: Case,
    account_id: str,
    traces: list[str],
    amount: int,
    refusal: GateRefusal,
) -> None:
    """Ask for the evidence that a bank's rule still needs."""
    if "STATEMENT" in refusal.reason and not case.statement_id:
        await ask(services, case, "HOW_IT_HAPPENED")
    if "POLICE_REPORT" in refusal.reason:
        await ask(services, case, "POLICE_REPORT")
    if "APPROVAL" in refusal.reason and await may_escalate(services, case.id, account_id, amount):
        await escalate(services, case, account_id, traces, amount)
        # Money that leaves meanwhile can bring the amount below the limit.
        await watch(services, case, account_id)


async def _unfrozen_balance(services: Services, case: Case, account_id: str) -> int:
    """What is left to freeze, from the account as we last saw it."""
    async with services.sessions() as session:
        seen = await session.get_one(SeenAccount, (case.run_id, account_id))
    balance = seen.record.get("balance")
    if balance is None:
        return sys.maxsize
    return balance - sum(freeze["amount"] for freeze in active_freezes(seen.record))


def active_freezes(account: dict) -> list[dict]:
    freezes = account.get("freezes") or account.get("own_freezes") or []
    return [f for f in freezes if f.get("status") not in {"LAPSED", "RELEASED"}]


async def covered_amount(services: Services, case_id: UUID, account_id: str) -> int:
    """Money already frozen, or in a freeze request that may still succeed."""
    requests = await actions_of(services, case_id, "REQUEST_FREEZE", account_id=account_id)
    async with services.sessions() as session:
        frozen = await session.scalar(
            select(func.coalesce(func.sum(Freeze.amount), 0)).where(
                Freeze.case_id == case_id,
                Freeze.account_id == account_id,
                Freeze.status.not_in(["LAPSED", "RELEASED"]),
            )
        )
    renewals = await _amounts_on_hold(services, case_id, account_id)
    asked = [r.body["amount"] for r in requests if is_open(r)]
    return frozen + sum(amount for amount in asked if amount not in renewals)


async def _amounts_on_hold(services: Services, case_id: UUID, account_id: str) -> set[int]:
    """Temporary freezes. The same request again only renews one, so it covers nothing new."""
    async with services.sessions() as session:
        return set(
            await session.scalars(
                select(Freeze.amount).where(
                    Freeze.case_id == case_id,
                    Freeze.account_id == account_id,
                    Freeze.kind == "TEMPORARY",
                    Freeze.status == "ACTIVE",
                )
            )
        )


async def _takes_no_more(services: Services, case_id: UUID, account_id: str) -> bool:
    """Did the bank answer a request for more money by only renewing the freeze it had?"""
    requests = await actions_of(services, case_id, "REQUEST_FREEZE", account_id=account_id)
    on_hold = await _amounts_on_hold(services, case_id, account_id)
    return any(
        (r.result or {}).get("renewed") and r.body["amount"] not in on_hold for r in requests
    ) and bool(on_hold)


async def confirm_ready_freezes(
    services: Services, case: Case, freezes: list[Freeze], city_now: datetime, *, renew: bool
) -> None:
    for freeze in freezes:
        if freeze.kind != "TEMPORARY" or freeze.status != "ACTIVE":
            continue
        confirmations = await actions_of(
            services, case.id, "CONFIRM_FREEZE", freeze_id=freeze.city_freeze_id
        )
        if any(is_open(c) or answer_status(c) == "ACCEPTED" for c in confirmations):
            continue
        refusals = [c for c in confirmations if c.status in {"DONE", "FAILED"}]
        report_wanted = freeze.amount > CONFIRM_WITHOUT_REPORT or any(
            (c.result or {}).get("reason") == "POLICE_REPORT_REQUIRED" for c in refusals
        )
        request = await _confirmation(services, case, freeze)
        if report_wanted and not case.police_report_id:
            await ask(services, case, "POLICE_REPORT")
        elif all(c.body != request for c in refusals):
            await send_action(services, case, request, Priority.FREEZE)
            continue
        # Not confirmed yet, so keep the freeze alive.
        if renew and freeze.expires_at and city_now >= freeze.expires_at - RENEW_BEFORE:
            await _renew(services, case, freeze)


async def _confirmation(services: Services, case: Case, freeze: Freeze) -> dict:
    policies = await policies_for(services, case.run_id, freeze.bank)
    rule = next((p for p in policies if p.action == "CONFIRM"), None)
    evidence = [*freeze.evidence, case.police_report_id]
    return {
        "type": "CONFIRM_FREEZE",
        "freeze_id": freeze.city_freeze_id,
        "basis": rule.basis if rule else freeze.basis,
        "evidence": list(dict.fromkeys(item for item in evidence if item)),
    }


async def _renew(services: Services, case: Case, freeze: Freeze) -> None:
    """The same request again extends a temporary freeze."""
    request = {
        "type": "REQUEST_FREEZE",
        "account_id": freeze.account_id,
        "amount": freeze.amount,
        "basis": freeze.basis,
        "evidence": list(freeze.evidence),
    }
    earlier = await actions_of(services, case.id, "REQUEST_FREEZE", account_id=freeze.account_id)
    if any(is_open(action) for action in earlier):
        return
    refusals = await refusals_of(services, case.id, "REQUEST_FREEZE", account_id=freeze.account_id)
    if next_request(request, refusals, []) == request:
        await send_action(services, case, request, Priority.FREEZE)


async def record_decision(
    services: Services,
    case: Case,
    flow: MoneyFlow,
    judgement: Judgement,
    *,
    outcome: str | None = None,
    basis: str | None = None,
    amount: int | None = None,
) -> None:
    """Record the judgement and what we did about it, unless nothing changed since last time."""
    reason = f"{outcome}. {judgement.reason}" if outcome else judgement.reason
    async with services.sessions.begin() as session:
        latest = await session.scalar(
            select(Decision)
            .where(Decision.case_id == case.id, Decision.account_id == flow.account_id)
            .order_by(Decision.at.desc())
            .limit(1)
        )
        if latest and (latest.verdict, latest.reason, latest.amount) == (
            judgement.verdict,
            reason,
            amount,
        ):
            return
        session.add(
            Decision(
                run_id=case.run_id,
                case_id=case.id,
                at=await city_time(services, case.run_id),
                type="FREEZE",
                verdict=judgement.verdict,
                reason=reason,
                account_id=flow.account_id,
                amount=amount,
                basis=basis,
                evidence=list(dict.fromkeys([*flow.traces, *judgement.evidence_ids])),
                signals=[s.model_dump(mode="json") for s in judgement.signals],
                unsure=judgement.unsure,
                decided_by=judgement.decided_by,
                corrections_used=judgement.corrections_used,
                innocent_explanation=judgement.innocent_explanation,
                unsure_about=judgement.unsure_about,
            )
        )
