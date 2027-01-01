"""Cases, as an admin, the caller's bank or a bank on the money trail may see them."""

from datetime import UTC, datetime

from fastapi import APIRouter, Request
from sqlalchemy import select

from app.db.models import (
    Case,
    CaseMessage,
    Decision,
    Document,
    Freeze,
    MoneyFlow,
    Run,
    RunBank,
)
from app.engine.clock import city_clock
from app.portal.auth import require_officer
from app.portal.corrections import corrections_of, describe_used
from app.portal.costs import costs_of_run
from app.portal.freezes import freeze_body
from app.portal.guard import page
from app.portal.money_map import build_money_map
from app.portal.timeline import build_timeline
from app.portal.visibility import (
    Viewer,
    bank_of,
    city_now,
    latest_run,
    stamp,
    view_case,
    viewer_of,
)

router = APIRouter()


@router.get("/api/runs")
async def list_runs(request: Request, limit: int = 20, offset: int = 0) -> dict:
    user = await require_officer(request)
    items = []
    async with request.app.state.database.sessions() as session:
        for run in await session.scalars(select(Run).order_by(Run.created_real.desc())):
            banks = await session.scalars(
                select(RunBank.bank).where(RunBank.run_id == run.id, RunBank.connected.is_(True))
            )
            cases = list(await session.scalars(select(Case).where(Case.run_id == run.id)))
            visible = [case for case in cases if await viewer_of(session, user, case)]
            items.append(
                {
                    "run_id": str(run.id),
                    "city_run_id": run.city_run_id,
                    "status": run.status,
                    "starts_at": stamp(run.starts_at),
                    "ends_at": stamp(run.ends_at),
                    "city_now": city_now(run),
                    "seconds_per_minute": run.seconds_per_minute,
                    "connected_banks": list(banks),
                    "case_count": len(visible),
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
    items = []
    async with request.app.state.database.sessions() as session:
        run = await latest_run(session, run_id)
        costs = await _cost_by_case(session, run)
        cases = list(await session.scalars(select(Case).where(Case.run_id == run.id)))
        for case in cases:
            viewer = await viewer_of(session, user, case)
            is_closed = case.state == "CLOSED"
            if viewer is None or (state and (state == "CLOSED") != is_closed):
                continue
            if outcome and case.outcome != outcome:
                continue
            summary = await _summary(session, case, run, viewer, costs)
            if attention and attention not in summary["attention"]:
                continue
            if viewer.is_admin and bank and bank not in summary["banks_involved"]:
                continue
            items.append(summary)
    items.sort(key=lambda item: item["opened_at"], reverse=True)
    items.sort(key=lambda item: ("URGENT" not in item["attention"], not item["attention"]))
    return page(items, limit, offset)


async def _cost_by_case(session, run: Run) -> dict[str, float]:
    costs = await costs_of_run(session, run)
    return {item["case_id"]: item["cost_usd"] for item in costs["by_case"]}


async def _summary(session, case: Case, run: Run, viewer: Viewer, costs: dict) -> dict:
    flows = list(await session.scalars(select(MoneyFlow).where(MoneyFlow.case_id == case.id)))
    freezes = await session.scalars(select(Freeze).where(Freeze.case_id == case.id))
    attention, reason = [], None
    if await is_unsure(session, case):
        attention, reason = ["UNSURE"], "A decision is still unsure"
    ends = [f.expires_at for f in freezes if f.kind == "TEMPORARY" and f.status == "ACTIVE"]
    if ends and run.status == "RUNNING":
        attention, reason = ["URGENT", *attention], _countdown(run, [end for end in ends if end])
    summary = {
        "case_id": str(case.id),
        "city_case_id": case.city_case_id,
        "kind": case.kind,
        "state": case.state,
        "outcome": case.outcome,
        "opened_at": stamp(case.opened_at),
        "closed_at": stamp(case.closed_at),
        "caller_bank": case.caller_bank,
        "banks_involved": sorted({case.caller_bank, *(flow.bank for flow in flows if flow.bank)}),
        "amount_stolen": case.amount_stolen,
        "amount_frozen": case.amount_frozen,
        "attention": attention,
        "attention_reason": reason,
        "linked_cases": len(await _cases_with_the_same_account(session, case)),
    }
    if viewer.hears_the_caller:
        summary["llm_cost_usd"] = costs.get(str(case.id), 0)
    return summary


async def is_unsure(session, case: Case) -> bool:
    """Is the newest decision about any account still a doubt?"""
    decisions = await session.scalars(
        select(Decision).where(Decision.case_id == case.id).order_by(Decision.at)
    )
    return any({decision.account_id: decision.unsure for decision in decisions}.values())


def _countdown(run: Run, ends: list[datetime]) -> str:
    clock = city_clock(run)
    if clock is None or not ends:
        return "A temporary freeze still needs to be confirmed"
    minutes = max(round((min(ends) - clock.now(datetime.now(UTC))).total_seconds() / 60), 0)
    return f"A temporary freeze ends in {minutes} city minutes"


@router.get("/api/cases/{case_id}")
async def one_case(case_id: str, request: Request) -> dict:
    user = await require_officer(request)
    async with request.app.state.database.sessions() as session:
        case, viewer = await view_case(session, user, case_id)
        run = await session.get_one(Run, case.run_id)
        costs = await _cost_by_case(session, run)
        return {
            **await _summary(session, case, run, viewer, costs),
            "view": viewer.view,
            "city_now": city_now(run),
            **await _callers_story(session, case, viewer),
            "accounts": await _accounts(session, case, viewer),
            "decisions": await _decisions(session, case, viewer),
            "freezes": [
                freeze_body(freeze, case)
                for freeze in await session.scalars(select(Freeze).where(Freeze.case_id == case.id))
                if viewer.owns(freeze.account_id)
            ],
            "corrections": await corrections_of(session, case, viewer),
        }


async def _callers_story(session, case: Case, viewer: Viewer) -> dict:
    """Empty for a bank on the money trail. It must not learn who called, or what they said."""
    if not viewer.hears_the_caller:
        empty = {"summary": None, "message_to_caller": None, "report_to_bank": None}
        return {**empty, "messages": []}
    messages = await session.scalars(
        select(CaseMessage).where(CaseMessage.case_id == case.id).order_by(CaseMessage.at)
    )
    return {
        "summary": case.summary,
        "message_to_caller": case.message_to_caller,
        "report_to_bank": viewer.text(case.report_to_bank),
        "messages": [
            {
                "message_id": message.message_id,
                "at": stamp(message.at),
                "customer_name": case.customer_name,
                "text": message.text,
                "language": message.language,
            }
            for message in messages
        ],
    }


async def _accounts(session, case: Case, viewer: Viewer) -> list[dict]:
    decisions = await session.scalars(
        select(Decision).where(Decision.case_id == case.id).order_by(Decision.at)
    )
    newest = {decision.account_id: decision.verdict for decision in decisions}
    flows = await session.scalars(
        select(MoneyFlow).where(MoneyFlow.case_id == case.id).order_by(MoneyFlow.arrived_at)
    )
    return [
        {
            "account": viewer.account(flow.account_id),
            "bank": flow.bank,
            "masked": not viewer.owns(flow.account_id),
            "role": flow.role,
            "verdict": newest.get(flow.account_id),
            "stolen_received": flow.received,
            "stolen_left": flow.left,
        }
        for flow in flows
    ]


async def _decisions(session, case: Case, viewer: Viewer) -> list[dict]:
    titles = {
        document.id: document.title
        for document in await session.scalars(
            select(Document).where(Document.run_id == case.run_id)
        )
    }
    decisions = list(
        await session.scalars(
            select(Decision).where(Decision.case_id == case.id).order_by(Decision.at)
        )
    )
    used = await describe_used(session, decisions, viewer)
    return [
        {
            "decision_id": str(decision.id),
            "at": stamp(decision.at),
            "type": decision.type,
            "account": viewer.account(decision.account_id),
            "bank": bank_of(decision.account_id),
            "verdict": decision.verdict,
            "confidence": "LOW" if decision.unsure else "HIGH",
            "reason": viewer.text(decision.reason),
            "signals": [
                {**signal, "detail": viewer.text(signal.get("detail"))}
                for signal in decision.signals
            ],
            "innocent_explanation": viewer.text(decision.innocent_explanation),
            "unsure_about": [viewer.text(item) for item in decision.unsure_about],
            "documents": [
                {"id": decision.basis, "title": titles.get(decision.basis, decision.basis)}
            ]
            if decision.basis
            else [],
            "evidence": [viewer.text(item) for item in decision.evidence],
            "decided_by": decision.decided_by,
            "corrections_used": [used[id] for id in decision.corrections_used if id in used],
        }
        for decision in decisions
        if viewer.may_read_about(decision.account_id)
    ]


@router.get("/api/cases/{case_id}/timeline")
async def timeline(case_id: str, request: Request, after: int = 0) -> dict:
    user = await require_officer(request)
    async with request.app.state.database.sessions() as session:
        case, viewer = await view_case(session, user, case_id)
        items = await build_timeline(session, case, viewer)
    return {"items": [item for item in items if item["seq"] > after]}


@router.get("/api/cases/{case_id}/money-map")
async def money_map(case_id: str, request: Request) -> dict:
    user = await require_officer(request)
    async with request.app.state.database.sessions() as session:
        case, viewer = await view_case(session, user, case_id)
        return await build_money_map(session, case, viewer)


@router.get("/api/cases/{case_id}/links")
async def links(case_id: str, request: Request) -> dict:
    user = await require_officer(request)
    items, hidden = [], 0
    async with request.app.state.database.sessions() as session:
        case, viewer = await view_case(session, user, case_id)
        for other, account in (await _cases_with_the_same_account(session, case)).values():
            if await viewer_of(session, user, other) is None:
                hidden += 1
                continue
            items.append(
                {
                    "case_id": str(other.id),
                    "city_case_id": other.city_case_id,
                    "reason": "SAME_SUSPECT_ACCOUNT",
                    "account": viewer.account(account),
                    "outcome": other.outcome,
                }
            )
    return {"items": items, "hidden_count": hidden}


async def _cases_with_the_same_account(session, case: Case) -> dict:
    """Other cases whose stolen money reached an account of this case, with that account."""
    ours = set(
        await session.scalars(select(MoneyFlow.account_id).where(MoneyFlow.case_id == case.id))
    )
    suspects = ours - await _honest_everywhere(session, case, ours)
    rows = await session.execute(
        select(Case, MoneyFlow.account_id)
        .join(MoneyFlow, MoneyFlow.case_id == Case.id)
        .where(Case.run_id == case.run_id, Case.id != case.id, MoneyFlow.account_id.in_(suspects))
    )
    return {other.id: (other, account) for other, account in rows}


async def _honest_everywhere(session, case: Case, accounts: set[str]) -> set[str]:
    """Accounts whose newest verdict is INNOCENT in every case. A busy shop links nobody."""
    decisions = await session.scalars(
        select(Decision)
        .where(Decision.run_id == case.run_id, Decision.account_id.in_(accounts))
        .order_by(Decision.at)
    )
    newest = {(d.account_id, d.case_id): d.verdict for d in decisions}
    doubted = {account for (account, _), verdict in newest.items() if verdict != "INNOCENT"}
    return {account for account, _ in newest} - doubted
