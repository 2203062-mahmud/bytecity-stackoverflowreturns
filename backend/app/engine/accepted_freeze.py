"""Records a freeze that the bank accepted, however we learned of it."""

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Action, Case, Freeze, SeenAccount
from app.engine.clock import TEMPORARY_FREEZE


async def record_accepted_freeze(session: AsyncSession, action: Action, at: datetime) -> None:
    """Call it once the accepted answer is stored on the action."""
    kind = action.result.get("kind") or "PERMANENT"
    expires = at + TEMPORARY_FREEZE if kind == "TEMPORARY" else None
    freeze_id = action.result["freeze_id"]
    renewed = await session.scalar(
        select(Freeze).where(Freeze.run_id == action.run_id, Freeze.city_freeze_id == freeze_id)
    )
    if renewed:
        renewed.expires_at = expires
        return
    account = await session.get_one(SeenAccount, (action.run_id, action.body["account_id"]))
    session.add(
        Freeze(
            run_id=action.run_id,
            case_id=action.case_id,
            city_freeze_id=freeze_id,
            account_id=action.body["account_id"],
            bank=account.bank,
            amount=action.body["amount"],
            basis=action.body["basis"],
            kind=kind,
            status="ACTIVE",
            expires_at=expires,
            evidence=action.body.get("evidence") or [],
        )
    )
    case = await session.get_one(Case, action.case_id)
    case.amount_frozen += action.body["amount"]
