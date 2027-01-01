"""Questions about what a case has already asked for, and what came back."""

import uuid
from typing import Any

from sqlalchemy import select

from app.db.models import Action
from app.engine.handlers import Services
from app.rules.refusals import Refusal

OPEN = {"PENDING", "SENT", "UNKNOWN"}


async def actions_of(
    services: Services, case_id: uuid.UUID, kind: str, **fields: Any
) -> list[Action]:
    """A case's actions of one kind, oldest first. `fields` must match the request."""
    async with services.sessions() as session:
        actions = await session.scalars(
            select(Action)
            .where(Action.case_id == case_id, Action.type == kind)
            .order_by(Action.created_at)
        )
        return [
            action
            for action in actions
            if all(action.body.get(name) == value for name, value in fields.items())
        ]


def is_open(action: Action) -> bool:
    return action.status in OPEN


def answer_status(action: Action) -> str | None:
    return (action.result or {}).get("status")


async def refusals_of(
    services: Services, case_id: uuid.UUID, kind: str, **fields: Any
) -> list[Refusal]:
    return [
        Refusal(action.result.get("reason") or "UNKNOWN", action.body)
        for action in await actions_of(services, case_id, kind, **fields)
        if answer_status(action) == "REJECTED"
    ]


async def approval_for(
    services: Services, case_id: uuid.UUID, account_id: str, amount: int
) -> str | None:
    """The newest approval that covers this amount."""
    for action in reversed(await actions_of(services, case_id, "ESCALATE", account_id=account_id)):
        if answer_status(action) == "APPROVED" and action.body["amount"] >= amount:
            return action.result.get("evidence_id")
    return None


async def may_escalate(
    services: Services, case_id: uuid.UUID, account_id: str, amount: int
) -> bool:
    """Not while an answer is on its way, and not for an amount that was already refused."""
    return not any(
        is_open(action) or (answer_status(action) == "REFUSED" and amount >= action.body["amount"])
        for action in await actions_of(services, case_id, "ESCALATE", account_id=account_id)
    )
