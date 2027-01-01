"""Admin and bank-portal reads. Hidden fields are removed here, not in the page."""

import re
import uuid
from datetime import UTC, date, datetime

from fastapi import APIRouter, Request
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select

from app.api.errors import ApiError
from app.db.models import (
    Action,
    Case,
    CaseMessage,
    Correction,
    Decision,
    Document,
    Event,
    Freeze,
    LLMCallRow,
    MoneyFlow,
    Notice,
    PortalBank,
    PortalUser,
    Run,
    RunBank,
    SeenAccount,
    SeenTransfer,
)
from app.engine.clock import city_clock
from app.llm.contract import Verdict
from app.portal.auth import BANKS, require_admin, require_officer
from app.portal.costs import cost_report
from app.portal.guard import page
from app.portal.money_map import CASH, UNKNOWN, cashed_out, draw_money_map
from app.rules.force import LibraryDocument, force_of

router = APIRouter()
BANK_NAMES = {
    "BCB": "Byte City Bank",
    "DOEL": "Doel Wallet",
    "NEON": "Neon Bank",
    "OHB": "Old Harbour Bank",
    "SKY": "Skyline Bank",
}


# What a money map calls a stop that isn't an account.
LABELS = {CASH: "Cash", UNKNOWN: "Unknown account"}


class CorrectionBody(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    decision_id: uuid.UUID
    correct_verdict: Verdict
    reason: str = Field(min_length=1, max_length=2000)


class NoticeBody(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    title: str = Field(min_length=1)
    body: str = Field(min_length=1)
    starts_on: date | None = None
    ends_on: date | None = None

    def check_days(self) -> None:
        if self.starts_on and self.ends_on and self.ends_on < self.starts_on:
            message = "The last day can't be before the first day."
            raise ApiError(400, "INVALID_VALUE", message, "ends_on")


def _mask(account: str) -> str:
    return account[:3] + "••" + account[-2:] if len(account) > 5 else "••"


def _uuid(value: str, missing: str) -> uuid.UUID:
    try:
        return uuid.UUID(value)
    except ValueError:
        raise ApiError(404, "NOT_FOUND", missing) from None


def _as_date(value) -> date | None:
    if not value:
        return None
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    return date.fromisoformat(str(value)[:10])


ACCOUNT_ID = re.compile(r"\b(?:BC|DW|NB|OH|SK)-\d+\b")


def _visible(account: str | None, view: str, own: str | None) -> str | None:
    if not account:
        return account
    bank = _bank_of(account)
    if view == "ADMIN" or (own and bank == own):
        return account
    return _mask(account)


def _hide_accounts(text: str | None, view: str, own: str | None) -> str | None:
    if not text:
        return text
    return ACCOUNT_ID.sub(lambda match: _visible(match.group(0), view, own) or match.group(0), text)


async def _latest_run(session, run_id: str | None) -> Run:
    if run_id:
        run = await session.get(Run, _uuid(run_id, "There is no such run."))
    else:
        run = await session.scalar(select(Run).order_by(Run.created_real.desc()).limit(1))
    if run is None:
        raise ApiError(404, "NOT_FOUND", "There is no run yet.")
    return run


def _city_now(run: Run) -> str | None:
    clock = city_clock(run)
    if clock is None:
        return None
    return clock.now(datetime.now(UTC)).isoformat()


async def _case_for(session, user: PortalUser, case_id: str) -> tuple[Case, str]:
    case = await session.get(Case, _uuid(case_id, "There is no such case."))
    if case is None:
        raise ApiError(404, "NOT_FOUND", "There is no such case.")
    if user.role == "ADMIN":
        return case, "ADMIN"
    flows = list(await session.scalars(select(MoneyFlow).where(MoneyFlow.case_id == case.id)))
    banks = {flow.bank for flow in flows} | {case.caller_bank}
    if user.bank == case.caller_bank:
        return case, "CALLER_BANK"
    if user.bank in banks:
        return case, "TRAIL_BANK"
    raise ApiError(404, "NOT_FOUND", "There is no such case.")


@router.get("/api/admin/banks")
async def admin_banks(request: Request) -> dict:
    await require_admin(request)
    async with request.app.state.database.sessions() as session:
        users = list(await session.scalars(select(PortalUser).where(PortalUser.role == "OFFICER")))
        banks = {row.bank: row for row in await session.scalars(select(PortalBank))}
        latest = await session.scalar(select(Run).order_by(Run.created_real.desc()).limit(1))
        connected = set()
        if latest:
            connected = {
                row.bank
                for row in await session.scalars(
                    select(RunBank).where(RunBank.run_id == latest.id, RunBank.connected.is_(True))
                )
            }
        items = []
        for bank in sorted(BANKS):
            officers = [u for u in users if u.bank == bank]
            approved = any(u.status == "APPROVED" for u in officers)
            suspended = bool(banks.get(bank) and banks[bank].suspended)
            status = "SUSPENDED" if suspended else ("ACTIVE" if approved else "NONE")
            open_cases = await session.scalar(
                select(func.count()).where(Case.caller_bank == bank, Case.state != "CLOSED")
            )
            active = await session.scalar(
                select(func.count()).where(Freeze.bank == bank, Freeze.status == "ACTIVE")
            )
            items.append(
                {
                    "bank": bank,
                    "name": BANK_NAMES[bank],
                    "portal_status": status,
                    "connected_in_latest_run": bank in connected,
                    "open_cases": open_cases or 0,
                    "active_freezes": active or 0,
                    "officers": [
                        {
                            "officer_id": str(u.id),
                            "name": u.name,
                            "email": u.email,
                            "status": u.status,
                            "created_at_real": u.created_real.isoformat(),
                        }
                        for u in officers
                    ],
                }
            )
    return {"items": items}


async def _bank_payload(request: Request, bank: str) -> dict:
    data = await admin_banks(request)
    return next(item for item in data["items"] if item["bank"] == bank)


@router.post("/api/admin/officers/{officer_id}/approve")
async def approve(officer_id: str, request: Request) -> dict:
    await require_admin(request)
    async with request.app.state.database.sessions.begin() as session:
        user = await session.get(PortalUser, uuid.UUID(officer_id))
        if user is None or user.role != "OFFICER":
            raise ApiError(404, "NOT_FOUND", "There is no such officer.")
        user.status = "APPROVED"
        bank = user.bank
    return await _bank_payload(request, bank)


@router.post("/api/admin/officers/{officer_id}/reject")
async def reject(officer_id: str, request: Request) -> dict:
    await require_admin(request)
    async with request.app.state.database.sessions.begin() as session:
        user = await session.get(PortalUser, uuid.UUID(officer_id))
        if user is None or user.role != "OFFICER":
            raise ApiError(404, "NOT_FOUND", "There is no such officer.")
        user.status = "REJECTED"
        bank = user.bank
    return await _bank_payload(request, bank)


@router.post("/api/admin/banks/{bank}/suspend")
async def suspend(bank: str, request: Request) -> dict:
    await require_admin(request)
    if bank not in BANKS:
        raise ApiError(404, "NOT_FOUND", "There is no such bank.")
    async with request.app.state.database.sessions.begin() as session:
        row = await session.get(PortalBank, bank)
        if row is None:
            session.add(PortalBank(bank=bank, suspended=True))
        else:
            row.suspended = True
    return await _bank_payload(request, bank)


@router.post("/api/admin/banks/{bank}/reinstate")
async def reinstate(bank: str, request: Request) -> dict:
    await require_admin(request)
    async with request.app.state.database.sessions.begin() as session:
        row = await session.get(PortalBank, bank)
        if row:
            row.suspended = False
    return await _bank_payload(request, bank)


@router.get("/api/admin/overview")
async def overview(request: Request, run_id: str | None = None) -> dict:
    await require_admin(request)
    async with request.app.state.database.sessions() as session:
        run = await _latest_run(session, run_id)
        cases = list(await session.scalars(select(Case).where(Case.run_id == run.id)))
        freezes = list(await session.scalars(select(Freeze).where(Freeze.run_id == run.id)))
        decisions = list(await session.scalars(select(Decision).where(Decision.run_id == run.id)))
        flows = list(await session.scalars(select(MoneyFlow).where(MoneyFlow.run_id == run.id)))
        cost = await _cost_of(session, LLMCallRow.run_id == run.id)
        stolen_refs = [case.transfer_ref for case in cases if case.amount_stolen]
        thefts = list(
            await session.scalars(
                select(SeenTransfer).where(
                    SeenTransfer.run_id == run.id, SeenTransfer.ref.in_(stolen_refs)
                )
            )
        )
    unsure_cases = {d.case_id for d in decisions if d.unsure}
    stolen_cases = [
        c for c in cases if c.kind == "THEFT" and c.outcome not in {"REJECTED", "DUPLICATE"}
    ]
    stolen = sum(c.amount_stolen for c in stolen_cases)
    frozen = sum(f.amount for f in freezes if f.status == "ACTIVE")
    outcomes = {
        name: 0
        for name in [
            "RECOVERED",
            "PARTIAL",
            "LOST",
            "REJECTED",
            "DUPLICATE",
            "RELEASED",
            "RELEASE_REFUSED",
        ]
    }
    for case in cases:
        if case.outcome in outcomes:
            outcomes[case.outcome] += 1
    return {
        "run_id": str(run.id),
        "city_now": _city_now(run),
        "status": run.status,
        "cases": {
            "open": sum(1 for c in cases if c.state != "CLOSED"),
            "closed": sum(1 for c in cases if c.state == "CLOSED"),
            "unsure": sum(1 for c in cases if c.id in unsure_cases and c.state != "CLOSED"),
        },
        "outcomes": outcomes,
        "money": {
            "stolen": stolen,
            "frozen": frozen,
            "cashed_out": cashed_out(thefts, flows),
        },
        "failures": await _failure_count(request, run.id),
        "llm_cost_usd": cost,
        "banks": await _bank_totals(request, run.id, cases, freezes, flows),
    }


@router.get("/api/admin/failures")
async def failures(
    request: Request,
    run_id: str | None = None,
    type: str | None = None,
    limit: int = 20,
    offset: int = 0,
) -> dict:
    await require_admin(request)
    items = await _failures(request, run_id, type)
    return page(items, limit, offset)


@router.get("/api/admin/costs")
async def costs(request: Request, run_id: str | None = None) -> dict:
    await require_admin(request)
    async with request.app.state.database.sessions() as session:
        run = await _latest_run(session, run_id)
        calls = list(await session.scalars(select(LLMCallRow).where(LLMCallRow.run_id == run.id)))
        cases = list(await session.scalars(select(Case).where(Case.run_id == run.id)))
    return cost_report(calls, {case.id: case.city_case_id for case in cases})


@router.get("/api/runs")
async def list_runs(request: Request, limit: int = 20, offset: int = 0) -> dict:
    user = await require_officer(request)
    async with request.app.state.database.sessions() as session:
        runs = list(await session.scalars(select(Run).order_by(Run.created_real.desc())))
        items = []
        for run in runs:
            banks = [
                row.bank
                for row in await session.scalars(
                    select(RunBank).where(RunBank.run_id == run.id, RunBank.connected.is_(True))
                )
            ]
            cases = list(await session.scalars(select(Case).where(Case.run_id == run.id)))
            if user.role != "ADMIN":
                visible = []
                for case in cases:
                    try:
                        await _case_for(session, user, str(case.id))
                        visible.append(case)
                    except ApiError:
                        pass
                cases = visible
            items.append(
                {
                    "run_id": str(run.id),
                    "city_run_id": run.city_run_id,
                    "status": run.status,
                    "starts_at": run.starts_at.isoformat() if run.starts_at else None,
                    "ends_at": run.ends_at.isoformat() if run.ends_at else None,
                    "city_now": _city_now(run),
                    "seconds_per_minute": run.seconds_per_minute,
                    "connected_banks": banks,
                    "case_count": len(cases),
                }
            )
    return page(items, limit, offset)


@router.get("/api/cases")
async def list_cases(
    request: Request,
    run_id: str | None = None,
    state: str | None = None,
    attention: str | None = None,
    outcome: str | None = None,
    bank: str | None = None,
    limit: int = 20,
    offset: int = 0,
) -> dict:
    user = await require_officer(request)
    async with request.app.state.database.sessions() as session:
        run = await _latest_run(session, run_id)
        cases = list(await session.scalars(select(Case).where(Case.run_id == run.id)))
        items = []
        for case in cases:
            try:
                _, view = await _case_for(session, user, str(case.id))
            except ApiError:
                continue
            summary = await _case_summary(session, case, view)
            if state == "OPEN" and case.state == "CLOSED":
                continue
            if state == "CLOSED" and case.state != "CLOSED":
                continue
            if outcome and case.outcome != outcome:
                continue
            if attention and attention not in summary["attention"]:
                continue
            if user.role == "ADMIN" and bank and bank not in summary["banks_involved"]:
                continue
            summary.pop("view", None)
            items.append(summary)
    items.sort(
        key=lambda item: (
            0 if "URGENT" in item["attention"] else 1,
            0 if "UNSURE" in item["attention"] else 1,
            item["opened_at"],
        ),
        reverse=False,
    )
    items.sort(key=lambda item: item["opened_at"], reverse=True)
    items.sort(
        key=lambda item: (
            0 if "URGENT" in item["attention"] else 1 if "UNSURE" in item["attention"] else 2
        )
    )
    return page(items, limit, offset)


async def _case_summary(session, case: Case, view: str) -> dict:
    flows = list(await session.scalars(select(MoneyFlow).where(MoneyFlow.case_id == case.id)))
    decisions = list(await session.scalars(select(Decision).where(Decision.case_id == case.id)))
    freezes = list(await session.scalars(select(Freeze).where(Freeze.case_id == case.id)))
    banks = sorted({case.caller_bank, *(flow.bank for flow in flows if flow.bank)})
    attention = []
    reason = None
    if any(d.unsure for d in decisions):
        attention.append("UNSURE")
        reason = "A decision is still unsure"
    if any(f.kind == "TEMPORARY" and f.status == "ACTIVE" for f in freezes):
        attention.append("URGENT")
        reason = "A temporary freeze still needs to be confirmed"
    summary = {
        "case_id": str(case.id),
        "city_case_id": case.city_case_id,
        "kind": case.kind,
        "state": case.state,
        "outcome": case.outcome,
        "opened_at": case.opened_at.isoformat(),
        "closed_at": case.closed_at.isoformat() if case.closed_at else None,
        "caller_bank": case.caller_bank,
        "banks_involved": banks,
        "amount_stolen": case.amount_stolen,
        "amount_frozen": case.amount_frozen,
        "attention": attention,
        "attention_reason": reason,
        "linked_cases": await _linked_count(session, case),
        "view": view,
    }
    if view != "TRAIL_BANK":
        summary["llm_cost_usd"] = await _cost_of(session, LLMCallRow.case_id == case.id)
    return summary


async def _cost_of(session, which) -> float:
    total = await session.scalar(select(func.sum(LLMCallRow.cost_usd)).where(which))
    return round(total or 0, 6)


@router.get("/api/cases/{case_id}")
async def one_case(case_id: str, request: Request) -> dict:
    user = await require_officer(request)
    async with request.app.state.database.sessions() as session:
        case, view = await _case_for(session, user, case_id)
        run = await session.get_one(Run, case.run_id)
        messages = list(
            await session.scalars(select(CaseMessage).where(CaseMessage.case_id == case.id))
        )
        decisions = list(await session.scalars(select(Decision).where(Decision.case_id == case.id)))
        freezes = list(await session.scalars(select(Freeze).where(Freeze.case_id == case.id)))
        flows = list(await session.scalars(select(MoneyFlow).where(MoneyFlow.case_id == case.id)))
        corrections = list(
            await session.scalars(select(Correction).where(Correction.case_id == case.id))
        )
        documents = {
            row.id: row.title
            for row in await session.scalars(select(Document).where(Document.run_id == case.run_id))
        }
        used = await _describe_used_corrections(session, user, decisions)
        body = await _case_summary(session, case, view) | {
            "city_now": _city_now(run),
            "corrections": [],
        }
    if view != "TRAIL_BANK":
        body["summary"] = case.summary
        body["messages"] = [
            {
                "message_id": m.message_id,
                "at": m.at.isoformat(),
                "customer_name": case.customer_name,
                "text": m.text,
                "language": m.language,
            }
            for m in messages
        ]
        body["message_to_caller"] = case.message_to_caller
        body["report_to_bank"] = case.report_to_bank
    else:
        body["summary"] = None
        body["messages"] = []
        body["message_to_caller"] = None
        body["report_to_bank"] = None
    own = user.bank
    body["accounts"] = [
        {
            "account": flow.account_id
            if view == "ADMIN" or flow.bank == own
            else _mask(flow.account_id),
            "bank": flow.bank,
            "masked": not (view == "ADMIN" or flow.bank == own),
            "role": flow.role,
            "verdict": next(
                (d.verdict for d in decisions if d.account_id == flow.account_id), None
            ),
            "stolen_received": flow.received,
            "stolen_left": flow.left,
        }
        for flow in flows
    ]
    body["decisions"] = [
        {
            "decision_id": str(d.id),
            "at": d.at.isoformat(),
            "type": d.type,
            "account": _visible(d.account_id, view, own),
            "bank": _bank_of(d.account_id),
            "verdict": d.verdict,
            "confidence": "LOW" if d.unsure else "HIGH",
            "reason": _hide_accounts(d.reason, view, own),
            "signals": d.signals,
            "innocent_explanation": _innocent_explanation(d),
            "unsure_about": ["The decision is unsure"] if d.unsure else [],
            "documents": (
                [{"id": d.basis, "title": documents.get(d.basis, d.basis)}] if d.basis else []
            ),
            "evidence": d.evidence,
            "decided_by": d.decided_by,
            "corrections_used": [used[one] for one in d.corrections_used if one in used],
        }
        for d in decisions
        if view != "TRAIL_BANK" or (d.account_id and d.account_id.startswith(_prefix(own)))
    ]
    body["freezes"] = [
        {**_freeze(f), "account": _visible(f.account_id, view, own)}
        for f in freezes
        if view == "ADMIN" or f.bank == own or f.account_id.startswith(_prefix(own) or "")
    ]
    body["corrections"] = [
        {
            "correction_id": str(c.id),
            "decision_id": str(c.decision_id),
            "account": c.account_id,
            "correct_verdict": c.correct_verdict,
            "reason": c.reason,
            "created_at_real": c.created_real.isoformat(),
        }
        for c in corrections
        if view != "TRAIL_BANK" or (c.account_id and own and c.account_id.startswith(_prefix(own)))
    ]
    return body


async def _describe_used_corrections(
    session, user: PortalUser, decisions: list[Decision]
) -> dict[str, str]:
    """An officer's own words stay inside their bank. Others only learn that they were used."""
    ids = {uuid.UUID(one) for decision in decisions for one in decision.corrections_used}
    rows = await session.execute(
        select(Correction, Case.city_case_id, PortalUser.bank)
        .join(Case, Case.id == Correction.case_id)
        .join(PortalUser, PortalUser.id == Correction.officer_id)
        .where(Correction.id.in_(ids))
    )
    described = {}
    for correction, city_case_id, bank in rows:
        text = f"Correction by {BANK_NAMES[bank]}"
        if user.role == "ADMIN" or user.bank == bank:
            text += f" in {city_case_id}: {correction.correct_verdict}. {correction.reason}"
        described[str(correction.id)] = text
    return described


def _prefix(bank: str | None) -> str:
    return {"BCB": "BC-", "DOEL": "DW-", "NEON": "NB-", "OHB": "OH-", "SKY": "SK-"}.get(
        bank or "", ""
    )


def _bank_of(account: str | None) -> str | None:
    if not account:
        return None
    return {"BC": "BCB", "DW": "DOEL", "NB": "NEON", "OH": "OHB", "SK": "SKY"}.get(account[:2])


@router.get("/api/cases/{case_id}/timeline")
async def timeline(case_id: str, request: Request, after: int = 0) -> dict:
    user = await require_officer(request)
    async with request.app.state.database.sessions() as session:
        case, view = await _case_for(session, user, case_id)
        items = await _timeline(session, case, view, user.bank)
    return {"items": [item for item in items if item["seq"] > after]}


@router.get("/api/cases/{case_id}/money-map")
async def money_map(case_id: str, request: Request) -> dict:
    user = await require_officer(request)
    async with request.app.state.database.sessions() as session:
        case, view = await _case_for(session, user, case_id)
        flows = list(await session.scalars(select(MoneyFlow).where(MoneyFlow.case_id == case.id)))
        freezes = list(await session.scalars(select(Freeze).where(Freeze.case_id == case.id)))
        theft = None
        if case.amount_stolen and case.transfer_ref:
            theft = await session.get(SeenTransfer, (case.run_id, case.transfer_ref))
        shops = await _honest_shops(session, case, flows)

    def label(account: str, bank: str | None) -> str:
        if account in LABELS:
            return LABELS[account]
        return account if view == "ADMIN" or bank == user.bank else _mask(account)

    return draw_money_map(theft, flows, freezes, shops, label)


async def _honest_shops(session, case: Case, flows: list[MoneyFlow]) -> set[str]:
    """Shops that sold something for stolen money. They did nothing wrong, and keep it."""
    accounts = await session.scalars(
        select(SeenAccount).where(
            SeenAccount.run_id == case.run_id,
            SeenAccount.account_id.in_([flow.account_id for flow in flows]),
        )
    )
    shops = {a.account_id for a in accounts if a.record.get("type") in {"MERCHANT", "BUSINESS"}}
    return shops & await _cleared_accounts(session, case.run_id, shops)


async def _cleared_accounts(session, run_id: uuid.UUID, accounts: set[str]) -> set[str]:
    """Accounts whose newest verdict is INNOCENT in every case that judged them."""
    decisions = await session.scalars(
        select(Decision)
        .where(Decision.run_id == run_id, Decision.account_id.in_(accounts))
        .order_by(Decision.at)
    )
    newest = {(d.account_id, d.case_id): d.verdict for d in decisions}
    judged = {account for account, _ in newest}
    doubted = {account for (account, _), verdict in newest.items() if verdict != Verdict.INNOCENT}
    return judged - doubted


@router.get("/api/cases/{case_id}/links")
async def links(case_id: str, request: Request) -> dict:
    user = await require_officer(request)
    async with request.app.state.database.sessions() as session:
        case, _ = await _case_for(session, user, case_id)
        items = []
        hidden = 0
        seen = set()
        for flow in await _linked_flows(session, case):
            if flow.case_id in seen:
                continue
            seen.add(flow.case_id)
            other = await session.get(Case, flow.case_id)
            if other is None:
                continue
            try:
                await _case_for(session, user, str(other.id))
            except ApiError:
                hidden += 1
                continue
            account = flow.account_id
            if user.role != "ADMIN" and flow.bank != user.bank:
                account = _mask(account)
            items.append(
                {
                    "case_id": str(other.id),
                    "city_case_id": other.city_case_id,
                    "reason": "SAME_SUSPECT_ACCOUNT",
                    "account": account,
                    "outcome": other.outcome,
                }
            )
    return {"items": items, "hidden_count": hidden}


@router.get("/api/cases/{case_id}/corrections")
async def list_corrections(case_id: str, request: Request) -> dict:
    body = await one_case(case_id, request)
    return {"items": body["corrections"]}


@router.post("/api/cases/{case_id}/corrections", status_code=201)
async def add_correction(case_id: str, request: Request, body: CorrectionBody) -> dict:
    user = await require_officer(request)
    if user.role != "OFFICER":
        raise ApiError(403, "FORBIDDEN", "Only a bank officer can save a correction.")
    async with request.app.state.database.sessions.begin() as session:
        case, view = await _case_for(session, user, case_id)
        decision = await session.get(Decision, body.decision_id)
        visible = decision is not None and (
            view != "TRAIL_BANK" or _bank_of(decision.account_id) == user.bank
        )
        if not visible or decision.case_id != case.id:
            raise ApiError(404, "NOT_FOUND", "There is no such decision.")
        row = Correction(
            case_id=case.id,
            decision_id=decision.id,
            account_id=decision.account_id,
            correct_verdict=body.correct_verdict,
            reason=body.reason,
            officer_id=user.id,
        )
        session.add(row)
        await session.flush()
        return {
            "correction_id": str(row.id),
            "decision_id": str(row.decision_id),
            "account": row.account_id,
            "correct_verdict": row.correct_verdict,
            "reason": row.reason,
            "created_at_real": datetime.now(UTC).isoformat(),
        }


@router.get("/api/freezes")
async def list_freezes(
    request: Request,
    run_id: str | None = None,
    status: str | None = None,
    limit: int = 20,
    offset: int = 0,
) -> dict:
    user = await require_officer(request)
    async with request.app.state.database.sessions() as session:
        run = await _latest_run(session, run_id)
        rows = list(await session.scalars(select(Freeze).where(Freeze.run_id == run.id)))
    items = []
    for freeze in rows:
        bank = freeze.bank or _bank_of(freeze.account_id) or ""
        if status and freeze.status != status:
            continue
        if user.role != "ADMIN" and bank != user.bank:
            continue
        items.append(
            {
                **_freeze(freeze),
                "account": freeze.account_id
                if user.role == "ADMIN" or bank == user.bank
                else _mask(freeze.account_id),
            }
        )
    return page(items, limit, offset)


def _freeze(row: Freeze) -> dict:
    return {
        "freeze_id": row.city_freeze_id,
        "case_id": str(row.case_id),
        "bank": row.bank or _bank_of(row.account_id) or "",
        "account": row.account_id,
        "amount": row.amount,
        "kind": row.kind,
        "status": row.status,
        "basis": row.basis,
        "expires_at": row.expires_at.isoformat() if row.expires_at else None,
        "needs": ["POLICE_REPORT"] if row.kind == "TEMPORARY" else [],
    }


@router.get("/api/notices")
async def list_notices(request: Request, limit: int = 20, offset: int = 0) -> dict:
    user = await require_officer(request)
    if user.role != "OFFICER":
        raise ApiError(403, "FORBIDDEN", "Notices belong to a bank officer.")
    async with request.app.state.database.sessions() as session:
        rows = list(
            await session.scalars(
                select(Notice).where(Notice.bank == user.bank).order_by(Notice.updated_real.desc())
            )
        )
        names = await _officer_names(session, {row.updated_by for row in rows})
    return page([_notice(row, names.get(row.updated_by)) for row in rows], limit, offset)


@router.post("/api/notices", status_code=201)
async def add_notice(request: Request, body: NoticeBody) -> dict:
    user = await require_officer(request)
    if user.role != "OFFICER":
        raise ApiError(403, "FORBIDDEN", "Notices belong to a bank officer.")
    body.check_days()
    async with request.app.state.database.sessions.begin() as session:
        row = Notice(bank=user.bank, updated_by=user.id, **dict(body))
        session.add(row)
        await session.flush()
        return _notice(row, user.name)


@router.put("/api/notices/{notice_id}")
async def edit_notice(notice_id: str, request: Request, body: NoticeBody) -> dict:
    user = await require_officer(request)
    body.check_days()
    async with request.app.state.database.sessions.begin() as session:
        row = await session.get(Notice, _uuid(notice_id, "There is no such notice."))
        if row is None or row.bank != user.bank:
            raise ApiError(404, "NOT_FOUND", "There is no such notice.")
        row.title, row.body = body.title, body.body
        row.starts_on, row.ends_on = body.starts_on, body.ends_on
        row.updated_by, row.updated_real = user.id, datetime.now(UTC)
        return _notice(row, user.name)


@router.delete("/api/notices/{notice_id}", status_code=204)
async def delete_notice(notice_id: str, request: Request) -> None:
    user = await require_officer(request)
    async with request.app.state.database.sessions.begin() as session:
        row = await session.get(Notice, _uuid(notice_id, "There is no such notice."))
        if row is None or row.bank != user.bank:
            raise ApiError(404, "NOT_FOUND", "There is no such notice.")
        await session.delete(row)


def _notice(row: Notice, updated_by: str | None = None) -> dict:
    return {
        "notice_id": str(row.id),
        "bank": row.bank,
        "title": row.title,
        "body": row.body,
        "starts_on": row.starts_on.isoformat() if row.starts_on else None,
        "ends_on": row.ends_on.isoformat() if row.ends_on else None,
        "updated_by": updated_by or str(row.updated_by),
        "updated_at_real": row.updated_real.isoformat(),
    }


async def _officer_names(session, ids: set) -> dict:
    if not ids:
        return {}
    users = await session.scalars(select(PortalUser).where(PortalUser.id.in_(ids)))
    return {user.id: user.name for user in users}


@router.get("/api/documents")
async def list_documents(
    request: Request,
    run_id: str | None = None,
    issuer: str | None = None,
    in_force: bool | None = None,
    q: str | None = None,
    limit: int = 20,
    offset: int = 0,
) -> dict:
    await require_officer(request)
    async with request.app.state.database.sessions() as session:
        run = await _latest_run(session, run_id)
        rows = list(await session.scalars(select(Document).where(Document.run_id == run.id)))
    library = [
        LibraryDocument(
            row.id, row.issuer, row.title, row.effective, row.replaces, row.withdrawn_at, row.text
        )
        for row in rows
    ]
    on = (run.starts_at or datetime.now(UTC)).date()
    items = []
    for row in rows:
        force = force_of(
            LibraryDocument(
                row.id,
                row.issuer,
                row.title,
                row.effective,
                row.replaces,
                row.withdrawn_at,
                row.text,
            ),
            library,
            on,
        )
        if issuer and row.issuer != issuer:
            continue
        if in_force is True and not force.in_force:
            continue
        if in_force is False and force.in_force:
            continue
        if q and q.lower() not in row.title.lower() and q.lower() not in row.id.lower():
            continue
        items.append(
            {
                "id": row.id,
                "issuer": row.issuer,
                "title": row.title,
                "effective": row.effective.isoformat(),
                "format": row.format,
                "in_force": force.in_force,
                "why_not": force.why_not,
            }
        )
    return page(items, limit, offset)


@router.get("/api/documents/{document_id}/file")
async def document_file(document_id: str, request: Request) -> Response:
    await require_officer(request)
    try:
        content = await request.app.state.city.document_file(document_id)
    except Exception:
        raise ApiError(404, "NOT_FOUND", "There is no file for this document.") from None
    return Response(content, media_type="application/pdf")


@router.get("/api/documents/{document_id}")
async def one_document(document_id: str, request: Request, run_id: str | None = None) -> dict:
    await require_officer(request)
    async with request.app.state.database.sessions() as session:
        run = await _latest_run(session, run_id)
        rows = list(await session.scalars(select(Document).where(Document.run_id == run.id)))
        row = next((item for item in rows if item.id == document_id), None)
    if row is None:
        raise ApiError(404, "NOT_FOUND", "There is no such document.")
    library = [
        LibraryDocument(
            item.id,
            item.issuer,
            item.title,
            item.effective,
            item.replaces,
            item.withdrawn_at,
            item.text,
        )
        for item in rows
    ]
    on = (run.starts_at or datetime.now(UTC)).date()
    force = force_of(
        LibraryDocument(
            row.id, row.issuer, row.title, row.effective, row.replaces, row.withdrawn_at, row.text
        ),
        library,
        on,
    )
    return {
        "id": row.id,
        "issuer": row.issuer,
        "title": row.title,
        "effective": row.effective.isoformat(),
        "format": row.format,
        "body": row.text,
        "in_force": force.in_force,
        "why_not": force.why_not,
    }


async def _failures(request: Request, run_id: str | None, kind: str | None) -> list[dict]:
    async with request.app.state.database.sessions() as session:
        run = await _latest_run(session, run_id)
        events = list(
            await session.scalars(
                select(Event).where(Event.run_id == run.id, Event.error.is_not(None))
            )
        )
        actions = list(
            await session.scalars(
                select(Action).where(
                    Action.run_id == run.id, Action.status.in_(["FAILED", "UNKNOWN"])
                )
            )
        )
        recovered = list(
            await session.scalars(
                select(Action).where(
                    Action.run_id == run.id,
                    Action.status == "DONE",
                    Action.city_action_id.is_(None),
                    Action.type.in_(["REQUEST_FREEZE", "CONFIRM_FREEZE", "RELEASE_FREEZE"]),
                )
            )
        )
    items = []
    for event in events:
        items.append(
            {
                "id": str(event.id),
                "at": event.at.isoformat(),
                "type": "INTERNAL",
                "bank": event.payload.get("bank"),
                "case_id": None,
                "summary": event.error,
                "recovered": False,
                "recovery": None,
            }
        )
    for action in actions:
        error = (action.result or {}).get("error")
        if action.status == "UNKNOWN":
            failure_type = "BANK_TIMEOUT"
        elif error == "BANK_UNAVAILABLE":
            failure_type = "BANK_UNAVAILABLE"
        else:
            failure_type = "ACTION_REJECTED"
        items.append(
            {
                "id": str(action.id),
                "at": action.created_at.isoformat(),
                "type": failure_type,
                "bank": (action.body or {}).get("bank"),
                "case_id": str(action.case_id),
                "summary": f"{action.type} ended as {action.status}",
                "recovered": False,
                "recovery": None,
            }
        )
    for action in recovered:
        items.append(
            {
                "id": str(action.id),
                "at": action.created_at.isoformat(),
                "type": "BANK_TIMEOUT",
                "bank": (action.body or {}).get("bank"),
                "case_id": str(action.case_id),
                "summary": f"{action.type} had no answer, then the bank's list confirmed it",
                "recovered": True,
                "recovery": "Found in LIST_REQUESTS or the freeze record and adopted",
            }
        )
    if kind:
        items = [item for item in items if item["type"] == kind]
    return items


async def _failure_count(request: Request, run_id) -> int:
    return len(await _failures(request, str(run_id), None))


async def _bank_totals(
    request: Request, run_id, cases: list[Case], freezes: list[Freeze], flows: list[MoneyFlow]
) -> list[dict]:
    failures = await _failures(request, str(run_id), None)
    totals = []
    for bank in sorted(BANKS):
        involved = {
            case.id
            for case in cases
            if case.caller_bank == bank
            or any(flow.case_id == case.id and flow.bank == bank for flow in flows)
        }
        errors = [item["at"] for item in failures if item.get("bank") == bank]
        totals.append(
            {
                "bank": bank,
                "cases": len(involved),
                "frozen": sum(
                    freeze.amount
                    for freeze in freezes
                    if (freeze.bank or _bank_of(freeze.account_id)) == bank
                    and freeze.status == "ACTIVE"
                ),
                "last_error_at": max(errors) if errors else None,
            }
        )
    return totals


async def _linked_flows(session, case: Case) -> list[MoneyFlow]:
    """Stolen money from other cases that reached the same accounts as this case's money.

    Two victims who paid the same honest shop have nothing else in common.
    """
    accounts = set(
        await session.scalars(select(MoneyFlow.account_id).where(MoneyFlow.case_id == case.id))
    )
    suspects = accounts - await _cleared_accounts(session, case.run_id, accounts)
    return list(
        await session.scalars(
            select(MoneyFlow)
            .where(
                MoneyFlow.run_id == case.run_id,
                MoneyFlow.case_id != case.id,
                MoneyFlow.account_id.in_(suspects),
            )
            .order_by(MoneyFlow.id)
        )
    )


async def _linked_count(session, case: Case) -> int:
    return len({flow.case_id for flow in await _linked_flows(session, case)})


async def _timeline(session, case: Case, view: str, bank: str | None) -> list[dict]:
    items: list[dict] = []
    if view != "TRAIL_BANK":
        messages = list(
            await session.scalars(select(CaseMessage).where(CaseMessage.case_id == case.id))
        )
        for message in messages:
            items.append(
                _step(
                    message.at,
                    "MESSAGE",
                    "Caller message received",
                    {"message_id": message.message_id},
                )
            )
    decisions = list(await session.scalars(select(Decision).where(Decision.case_id == case.id)))
    for decision in decisions:
        if view == "TRAIL_BANK" and not (
            decision.account_id and decision.account_id.startswith(_prefix(bank))
        ):
            continue
        title = "Decision recorded" if view != "TRAIL_BANK" else "Decision on this bank's account"
        items.append(
            _step(
                decision.at,
                "DECISION",
                title,
                {"account": _visible(decision.account_id, view, bank), "basis": decision.basis},
                result=decision.verdict,
                decision_id=str(decision.id),
            )
        )
    actions = list(await session.scalars(select(Action).where(Action.case_id == case.id)))
    for action in actions:
        account = (action.body or {}).get("account_id")
        if view == "TRAIL_BANK" and account and not str(account).startswith(_prefix(bank)):
            continue
        status = (
            action.status if action.status in {"PENDING", "DONE", "FAILED", "UNKNOWN"} else "DONE"
        )
        items.append(
            _step(
                action.created_at,
                "ACTION",
                _action_title(action),
                {"action_type": action.type, "account": _visible(account, view, bank)},
                result=(action.result or {}).get("status"),
                status=status,
            )
        )
    if case.closed_at:
        items.append(
            _step(case.closed_at, "CLOSE", case.outcome or "CLOSED", None, result=case.outcome)
        )
    items.sort(key=lambda item: item["at"])
    for index, item in enumerate(items, start=1):
        item["seq"] = index
    return items


def _innocent_explanation(decision: Decision) -> str | None:
    marker = "Innocent explanation considered:"
    if marker in decision.reason:
        rest = decision.reason.split(marker, 1)[1]
        return rest.split("Still unknown:", 1)[0].strip() or None
    if decision.verdict == "INNOCENT":
        return decision.reason
    return None


def _action_title(action: Action) -> str:
    body = action.body or {}
    amount = body.get("amount")
    account = body.get("account_id")
    titles = {
        "ASK_CALLER": "Asked the caller for more information",
        "WATCH_ACCOUNT": "Started watching an account",
        "REQUEST_FREEZE": "Asked the bank to freeze money",
        "CONFIRM_FREEZE": "Asked the bank to confirm a freeze",
        "RELEASE_FREEZE": "Asked the bank to release a freeze",
        "ESCALATE": "Asked a supervisor to approve a freeze",
        "SEND_CODE": "Sent a verification code",
        "LIST_REQUESTS": "Asked the bank which freeze requests it received",
    }
    title = titles.get(action.type, action.type)
    if amount:
        title += f" ({amount:,} Tk)"
    if account:
        title += f" on {account}"
    return title


def _step(at, kind, title, detail, *, result=None, status="DONE", decision_id=None) -> dict:
    stamp = at.isoformat()
    return {
        "seq": 0,
        "at": stamp,
        "finished_at": stamp,
        "type": kind,
        "title": title,
        "result": result,
        "status": status,
        "decision_id": decision_id,
        "detail": detail,
    }
