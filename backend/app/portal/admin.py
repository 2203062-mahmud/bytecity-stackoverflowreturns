"""The admin's pages: banks and their officers, the overview, failures and costs."""

from fastapi import APIRouter, Request
from sqlalchemy import func, select

from app.api.errors import ApiError
from app.db.models import Case, Freeze, MoneyFlow, PortalBank, PortalUser, Run, RunBank
from app.portal.auth import BANKS, require_admin
from app.portal.cases import is_unsure
from app.portal.costs import costs_of_run
from app.portal.failures import failures_of
from app.portal.guard import page
from app.portal.money_map import build_money_map
from app.portal.visibility import BANK_NAMES, Viewer, city_now, latest_run, parse_id

router = APIRouter()
OUTCOMES = [
    "RECOVERED",
    "PARTIAL",
    "LOST",
    "REJECTED",
    "DUPLICATE",
    "RELEASED",
    "RELEASE_REFUSED",
]
NOT_STOLEN = {"REJECTED", "DUPLICATE"}  # A false claim, and money that another case counts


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
    return await _set_officer_status(request, officer_id, "APPROVED")


@router.post("/api/admin/officers/{officer_id}/reject")
async def reject(officer_id: str, request: Request) -> dict:
    return await _set_officer_status(request, officer_id, "REJECTED")


async def _set_officer_status(request: Request, officer_id: str, status: str) -> dict:
    await require_admin(request)
    async with request.app.state.database.sessions.begin() as session:
        user = await session.get(PortalUser, parse_id(officer_id))
        if user is None or user.role != "OFFICER":
            raise ApiError(404, "NOT_FOUND", "There is no such officer.")
        user.status = status
    return await _bank_payload(request, user.bank)


@router.post("/api/admin/banks/{bank}/suspend")
async def suspend(bank: str, request: Request) -> dict:
    return await _set_suspended(request, bank, True)


@router.post("/api/admin/banks/{bank}/reinstate")
async def reinstate(bank: str, request: Request) -> dict:
    return await _set_suspended(request, bank, False)


async def _set_suspended(request: Request, bank: str, suspended: bool) -> dict:
    await require_admin(request)
    if bank not in BANKS:
        raise ApiError(404, "NOT_FOUND", "There is no such bank.")
    async with request.app.state.database.sessions.begin() as session:
        await session.merge(PortalBank(bank=bank, suspended=suspended))
    return await _bank_payload(request, bank)


@router.get("/api/admin/overview")
async def overview(request: Request, run_id: str | None = None) -> dict:
    admin = await require_admin(request)
    async with request.app.state.database.sessions() as session:
        run = await latest_run(session, run_id)
        cases = list(await session.scalars(select(Case).where(Case.run_id == run.id)))
        freezes = list(await session.scalars(select(Freeze).where(Freeze.run_id == run.id)))
        thefts = [c for c in cases if c.kind == "THEFT" and c.outcome not in NOT_STOLEN]
        maps = [await build_money_map(session, c, Viewer(admin, "ADMIN")) for c in thefts]
        banks_of = {case.id: {case.caller_bank} for case in cases}
        for flow in await session.scalars(select(MoneyFlow).where(MoneyFlow.run_id == run.id)):
            banks_of[flow.case_id].add(flow.bank)
        unsure = [case for case in cases if await is_unsure(session, case)]
        failures = await failures_of(session, run)
        costs = await costs_of_run(session, run)
    active = [freeze for freeze in freezes if freeze.status == "ACTIVE"]
    return {
        "run_id": str(run.id),
        "city_now": city_now(run),
        "status": run.status,
        "cases": {
            "open": sum(1 for case in cases if case.state != "CLOSED"),
            "closed": sum(1 for case in cases if case.state == "CLOSED"),
            "unsure": len(unsure),
        },
        "outcomes": {name: sum(1 for c in cases if c.outcome == name) for name in OUTCOMES},
        "money": {
            "stolen": sum(case.amount_stolen for case in thefts),
            "frozen": sum(freeze.amount for freeze in active),
            "cashed_out": sum(money["totals"]["cashed_out"] for money in maps),
        },
        "failures": len(failures),
        "llm_cost_usd": costs["total_usd"],
        "banks": [
            {
                "bank": bank,
                "cases": sum(1 for case in cases if bank in banks_of[case.id]),
                "frozen": sum(freeze.amount for freeze in active if freeze.bank == bank),
                "last_error_at": next((f["at"] for f in failures if f["bank"] == bank), None),
            }
            for bank in sorted(BANKS)
        ],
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
    async with request.app.state.database.sessions() as session:
        run = await latest_run(session, run_id)
        items = await failures_of(session, run, type)
    return page(items, limit, offset)


@router.get("/api/admin/costs")
async def costs(request: Request, run_id: str | None = None) -> dict:
    await require_admin(request)
    async with request.app.state.database.sessions() as session:
        return await costs_of_run(session, await latest_run(session, run_id))
