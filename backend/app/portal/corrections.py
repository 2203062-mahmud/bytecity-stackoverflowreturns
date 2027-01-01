"""An officer's corrections. The AI weighs them in later, similar cases."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Request
from pydantic import BaseModel, StringConstraints
from sqlalchemy import select

from app.api.errors import ApiError
from app.db.models import Case, Correction, Decision, PortalUser
from app.llm.contract import Verdict
from app.portal.auth import require_officer
from app.portal.visibility import BANK_NAMES, Viewer, view_case

router = APIRouter()
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=5000)]


class NewCorrection(BaseModel):
    decision_id: uuid.UUID
    correct_verdict: Verdict
    reason: Text


@router.get("/api/cases/{case_id}/corrections")
async def list_corrections(case_id: str, request: Request) -> dict:
    user = await require_officer(request)
    async with request.app.state.database.sessions() as session:
        case, viewer = await view_case(session, user, case_id)
        return {"items": await corrections_of(session, case, viewer)}


@router.post("/api/cases/{case_id}/corrections", status_code=201)
async def add_correction(case_id: str, body: NewCorrection, request: Request) -> dict:
    user = await require_officer(request)
    if user.role != "OFFICER":
        raise ApiError(403, "FORBIDDEN", "Only a bank officer can save a correction.")
    async with request.app.state.database.sessions.begin() as session:
        case, viewer = await view_case(session, user, case_id)
        decision = await session.get(Decision, body.decision_id)
        known = decision is not None and decision.case_id == case.id
        if not known or not viewer.may_read_about(decision.account_id):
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
        await session.refresh(row)
        return _correction(row, viewer)


async def corrections_of(session, case: Case, viewer: Viewer) -> list[dict]:
    rows = await session.scalars(
        select(Correction).where(Correction.case_id == case.id).order_by(Correction.created_real)
    )
    return [_correction(row, viewer) for row in rows if viewer.may_read_about(row.account_id)]


async def describe_used(session, decisions: list[Decision], viewer: Viewer) -> dict[str, str]:
    """By id. What an officer wrote is for their own bank; others only learn that it was used."""
    ids = {uuid.UUID(one) for decision in decisions for one in decision.corrections_used}
    rows = await session.execute(
        select(Correction, Case.city_case_id, PortalUser.bank)
        .join(Case, Case.id == Correction.case_id)
        .join(PortalUser, PortalUser.id == Correction.officer_id)
        .where(Correction.id.in_(ids))
    )
    described = {}
    for row, city_case_id, bank in rows:
        text = f"Correction by {BANK_NAMES[bank]}"
        if viewer.is_admin or viewer.bank == bank:
            text += f" in {city_case_id}: {row.correct_verdict}. {row.reason}"
        described[str(row.id)] = text
    return described


def _correction(row: Correction, viewer: Viewer) -> dict:
    return {
        "correction_id": str(row.id),
        "decision_id": str(row.decision_id),
        "account": viewer.account(row.account_id),
        "correct_verdict": row.correct_verdict,
        "reason": viewer.text(row.reason),
        "created_at_real": row.created_real.isoformat(),
    }
