"""Stores a bank's or a caller's answer to an action, however we learned of it."""

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Action, Case, Freeze
from app.engine.accepted_freeze import record_accepted_freeze


async def apply_answer(session: AsyncSession, action: Action, result: dict, at: datetime) -> None:
    action.status = "DONE"
    action.result = result
    action.finished_at = at
    if action.type == "ASK_CALLER" and result.get("status") == "AVAILABLE":
        case = await session.get_one(Case, action.case_id)
        keep_statement(case, action.body["info"], result)
    if result.get("status") != "ACCEPTED":
        return
    if action.type == "REQUEST_FREEZE":
        await record_accepted_freeze(session, action, at)
    if action.type in {"CONFIRM_FREEZE", "RELEASE_FREEZE"}:
        await _change_freeze(session, action)


async def _change_freeze(session: AsyncSession, action: Action) -> None:
    freeze = await session.scalar(
        select(Freeze).where(
            Freeze.run_id == action.run_id,
            Freeze.city_freeze_id == action.body.get("freeze_id"),
        )
    )
    if freeze is None:  # An earlier shift's freeze. We may release it, but don't store it.
        return
    if action.type == "RELEASE_FREEZE":
        if freeze.status != "RELEASED":
            case = await session.get_one(Case, freeze.case_id)
            case.amount_frozen = max(case.amount_frozen - freeze.amount, 0)
        freeze.status = "RELEASED"
        return
    freeze.kind = "PERMANENT"
    freeze.status = "ACTIVE"
    freeze.basis = action.body["basis"]
    freeze.evidence = action.body["evidence"]
    freeze.expires_at = None


def keep_statement(case: Case, info: str | None, answer: dict) -> None:
    """Remember the id of what the caller said, to use it as evidence."""
    if info != "POLICE_REPORT" and answer.get("evidence_id"):
        case.statement_id = answer["evidence_id"]
