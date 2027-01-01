"""Admin and bank-portal reads. Hidden fields are removed here, not in the page."""

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Request
from fastapi.responses import Response
from sqlalchemy import func, select

from app.api.errors import ApiError
from app.db.models import (
    Case,
    CaseMessage,
    Correction,
    Decision,
    Document,
    Freeze,
    MoneyFlow,
    Notice,
    PortalBank,
    PortalUser,
    Run,
    RunBank,
    Timeline,
)
from app.engine.clock import city_clock
from app.portal.auth import BANKS, require_admin, require_officer

router = APIRouter()
BANK_NAMES = {
    "BCB": "Byte City Bank",
    "DOEL": "Doel Wallet",
    "NEON": "Neon Bank",
    "OHB": "Old Harbour Bank",
    "SKY": "Skyline Bank",
}


def _mask(account: str) -> str:
    return account[:3] + "••" + account[-2:] if len(account) > 5 else "••"


async def _latest_run(session, run_id: str | None) -> Run:
    if run_id:
        run = await session.get(Run, uuid.UUID(run_id))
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
    case = await session.get(Case, uuid.UUID(case_id))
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
            "unsure": 0,
        },
        "outcomes": outcomes,
        "money": {
            "stolen": sum(c.amount_stolen for c in cases),
            "frozen": sum(f.amount for f in freezes if f.status == "ACTIVE"),
            "cashed_out": 0,
        },
        "failures": 0,
        "llm_cost_usd": 0,
        "banks": [],
    }


@router.get("/api/admin/failures")
async def failures(request: Request, run_id: str | None = None) -> dict:
    await require_admin(request)
    async with request.app.state.database.sessions() as session:
        await _latest_run(session, run_id)
    return {"items": [], "total": 0, "limit": 20, "offset": 0}


@router.get("/api/admin/costs")
async def costs(request: Request, run_id: str | None = None) -> dict:
    await require_admin(request)
    async with request.app.state.database.sessions() as session:
        await _latest_run(session, run_id)
    return {
        "total_usd": 0,
        "cases_usd": 0,
        "no_case_usd": 0,
        "shared_usd": 0,
        "by_model": [],
        "by_case": [],
    }


@router.get("/api/runs")
async def list_runs(request: Request) -> dict:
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
    return {"items": items, "total": len(items), "limit": 20, "offset": 0}


@router.get("/api/cases")
async def list_cases(request: Request, run_id: str | None = None) -> dict:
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
            items.append(_case_summary(case, view))
    return {"items": items, "total": len(items), "limit": 20, "offset": 0}


def _case_summary(case: Case, view: str) -> dict:
    return {
        "case_id": str(case.id),
        "city_case_id": case.city_case_id,
        "kind": case.kind,
        "state": case.state,
        "outcome": case.outcome,
        "opened_at": case.opened_at.isoformat(),
        "closed_at": case.closed_at.isoformat() if case.closed_at else None,
        "caller_bank": case.caller_bank,
        "amount_stolen": case.amount_stolen,
        "amount_frozen": case.amount_frozen,
        "view": view,
    }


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
    body = _case_summary(case, view) | {"city_now": _city_now(run), "corrections": []}
    if view != "TRAIL_BANK":
        body["summary"] = case.summary
        body["messages"] = [
            {
                "message_id": m.message_id,
                "at": m.at.isoformat(),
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
            "account": d.account_id,
            "verdict": d.verdict,
            "reason": d.reason,
            "signals": d.signals,
            "evidence": d.evidence,
            "decided_by": d.decided_by,
        }
        for d in decisions
        if view != "TRAIL_BANK" or (d.account_id and d.account_id.startswith(_prefix(own)))
    ]
    body["freezes"] = [
        {
            "freeze_id": f.city_freeze_id,
            "account": f.account_id,
            "amount": f.amount,
            "kind": f.kind,
            "status": f.status,
            "basis": f.basis,
        }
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


def _prefix(bank: str | None) -> str:
    return {"BCB": "BC-", "DOEL": "DW-", "NEON": "NB-", "OHB": "OH-", "SKY": "SK-"}.get(
        bank or "", ""
    )


@router.get("/api/cases/{case_id}/timeline")
async def timeline(case_id: str, request: Request, after: int = 0) -> dict:
    user = await require_officer(request)
    async with request.app.state.database.sessions() as session:
        case, view = await _case_for(session, user, case_id)
        rows = list(
            await session.scalars(
                select(Timeline)
                .where(Timeline.case_id == case.id, Timeline.seq > after)
                .order_by(Timeline.seq)
            )
        )
    items = []
    for row in rows:
        title = row.title
        if view == "TRAIL_BANK":
            title = row.type
        items.append(
            {
                "seq": row.seq,
                "at": row.at.isoformat(),
                "type": row.type,
                "title": title,
                "status": row.status,
                "detail": row.detail if view != "TRAIL_BANK" else None,
            }
        )
    return {"items": items}


@router.get("/api/cases/{case_id}/money-map")
async def money_map(case_id: str, request: Request) -> dict:
    user = await require_officer(request)
    async with request.app.state.database.sessions() as session:
        case, view = await _case_for(session, user, case_id)
        flows = list(await session.scalars(select(MoneyFlow).where(MoneyFlow.case_id == case.id)))
        freezes = list(await session.scalars(select(Freeze).where(Freeze.case_id == case.id)))
    frozen = sum(f.amount for f in freezes if f.status == "ACTIVE" and f.kind == "PERMANENT")
    stolen = case.amount_stolen
    left = sum(f.left for f in flows)
    return {
        "nodes": [
            {
                "id": flow.account_id,
                "label": flow.account_id
                if view == "ADMIN" or flow.bank == user.bank
                else _mask(flow.account_id),
                "bank": flow.bank,
                "role": flow.role,
                "stolen_left": flow.left,
                "frozen": 0,
            }
            for flow in flows
        ],
        "edges": [],
        "totals": {
            "stolen": stolen,
            "frozen": frozen,
            "cashed_out": max(stolen - frozen - left, 0),
            "at_merchants": 0,
            "not_frozen": max(left - frozen, 0),
        },
    }


@router.get("/api/cases/{case_id}/links")
async def links(case_id: str, request: Request) -> dict:
    user = await require_officer(request)
    async with request.app.state.database.sessions() as session:
        await _case_for(session, user, case_id)
    return {"items": [], "hidden_count": 0}


@router.get("/api/cases/{case_id}/corrections")
async def list_corrections(case_id: str, request: Request) -> dict:
    body = await one_case(case_id, request)
    return {"items": body["corrections"]}


@router.post("/api/cases/{case_id}/corrections", status_code=201)
async def add_correction(case_id: str, request: Request) -> dict:
    user = await require_officer(request)
    if user.role != "OFFICER":
        raise ApiError(403, "FORBIDDEN", "Only a bank officer can save a correction.")
    body = await request.json()
    async with request.app.state.database.sessions.begin() as session:
        case, _ = await _case_for(session, user, case_id)
        decision = await session.get(Decision, uuid.UUID(body["decision_id"]))
        if decision is None or decision.case_id != case.id:
            raise ApiError(404, "NOT_FOUND", "There is no such decision.")
        row = Correction(
            case_id=case.id,
            decision_id=decision.id,
            account_id=decision.account_id,
            correct_verdict=body["correct_verdict"],
            reason=body["reason"],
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
async def list_freezes(request: Request, run_id: str | None = None) -> dict:
    user = await require_officer(request)
    async with request.app.state.database.sessions() as session:
        run = await _latest_run(session, run_id)
        rows = list(await session.scalars(select(Freeze).where(Freeze.run_id == run.id)))
    items = []
    for freeze in rows:
        if (
            user.role != "ADMIN"
            and freeze.bank not in {"", user.bank}
            and not freeze.account_id.startswith(_prefix(user.bank))
        ):
            continue
        items.append(
            {
                "freeze_id": freeze.city_freeze_id,
                "case_id": str(freeze.case_id),
                "bank": freeze.bank,
                "account": freeze.account_id,
                "amount": freeze.amount,
                "kind": freeze.kind,
                "status": freeze.status,
                "basis": freeze.basis,
                "expires_at": freeze.expires_at.isoformat() if freeze.expires_at else None,
            }
        )
    return {"items": items, "total": len(items), "limit": 20, "offset": 0}


@router.get("/api/notices")
async def list_notices(request: Request) -> dict:
    user = await require_officer(request)
    if user.role != "OFFICER":
        raise ApiError(403, "FORBIDDEN", "Notices belong to a bank officer.")
    async with request.app.state.database.sessions() as session:
        rows = list(await session.scalars(select(Notice).where(Notice.bank == user.bank)))
    return {"items": [_notice(row) for row in rows]}


@router.post("/api/notices", status_code=201)
async def add_notice(request: Request) -> dict:
    user = await require_officer(request)
    if user.role != "OFFICER":
        raise ApiError(403, "FORBIDDEN", "Notices belong to a bank officer.")
    body = await request.json()
    async with request.app.state.database.sessions.begin() as session:
        row = Notice(
            bank=user.bank,
            title=body["title"],
            body=body["body"],
            starts_on=body.get("starts_on"),
            ends_on=body.get("ends_on"),
            updated_by=user.id,
        )
        session.add(row)
        await session.flush()
        return _notice(row)


@router.put("/api/notices/{notice_id}")
async def edit_notice(notice_id: str, request: Request) -> dict:
    user = await require_officer(request)
    body = await request.json()
    async with request.app.state.database.sessions.begin() as session:
        row = await session.get(Notice, uuid.UUID(notice_id))
        if row is None or row.bank != user.bank:
            raise ApiError(404, "NOT_FOUND", "There is no such notice.")
        row.title, row.body = body["title"], body["body"]
        row.updated_by = user.id
        return _notice(row)


@router.delete("/api/notices/{notice_id}", status_code=204)
async def delete_notice(notice_id: str, request: Request) -> None:
    user = await require_officer(request)
    async with request.app.state.database.sessions.begin() as session:
        row = await session.get(Notice, uuid.UUID(notice_id))
        if row is None or row.bank != user.bank:
            raise ApiError(404, "NOT_FOUND", "There is no such notice.")
        await session.delete(row)


def _notice(row: Notice) -> dict:
    return {
        "notice_id": str(row.id),
        "bank": row.bank,
        "title": row.title,
        "body": row.body,
        "starts_on": row.starts_on.isoformat() if row.starts_on else None,
        "ends_on": row.ends_on.isoformat() if row.ends_on else None,
        "updated_by": str(row.updated_by),
        "updated_at_real": row.updated_real.isoformat(),
    }


@router.get("/api/documents")
async def list_documents(request: Request, run_id: str | None = None) -> dict:
    await require_officer(request)
    async with request.app.state.database.sessions() as session:
        run = await _latest_run(session, run_id)
        rows = list(await session.scalars(select(Document).where(Document.run_id == run.id)))
    return {
        "items": [
            {
                "id": row.id,
                "issuer": row.issuer,
                "title": row.title,
                "effective": row.effective.isoformat(),
                "format": row.format,
                "in_force": row.withdrawn_at is None,
                "why_not": None,
            }
            for row in rows
        ],
        "total": len(rows),
        "limit": 20,
        "offset": 0,
    }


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
        row = await session.get(Document, (run.id, document_id))
    if row is None:
        raise ApiError(404, "NOT_FOUND", "There is no such document.")
    return {
        "id": row.id,
        "issuer": row.issuer,
        "title": row.title,
        "effective": row.effective.isoformat(),
        "format": row.format,
        "body": row.text,
        "in_force": row.withdrawn_at is None,
    }
