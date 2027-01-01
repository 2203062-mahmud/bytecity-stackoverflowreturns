"""Freezes, as the bank that holds the money sees them."""

from fastapi import APIRouter, Request
from sqlalchemy import select

from app.db.models import Case, Freeze
from app.portal.auth import require_officer
from app.portal.guard import page
from app.portal.visibility import bank_of, latest_run, stamp

router = APIRouter()
NEEDS_REPORT_ABOVE = 25000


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
        run = await latest_run(session, run_id)
        rows = await session.execute(
            select(Freeze, Case)
            .join(Case, Case.id == Freeze.case_id)
            .where(Freeze.run_id == run.id)
        )
        items = [freeze_body(freeze, case) for freeze, case in rows]
    items = [
        item
        for item in items
        if (not status or item["status"] == status)
        and (user.role == "ADMIN" or item["bank"] == user.bank)
    ]
    return page(items, limit, offset)


def freeze_body(freeze: Freeze, case: Case) -> dict:
    waits = freeze.kind == "TEMPORARY" and freeze.status == "ACTIVE"
    report_missing = freeze.amount > NEEDS_REPORT_ABOVE and not case.police_report_id
    return {
        "freeze_id": freeze.city_freeze_id,
        "case_id": str(freeze.case_id),
        "bank": freeze.bank or bank_of(freeze.account_id),
        "account": freeze.account_id,
        "amount": freeze.amount,
        "kind": freeze.kind,
        "status": freeze.status,
        "basis": freeze.basis,
        "expires_at": stamp(freeze.expires_at),
        "needs": ["POLICE_REPORT"] if waits and report_missing else [],
    }
