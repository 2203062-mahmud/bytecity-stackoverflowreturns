"""Keeps what every model call cost, so that a case can show its price."""

import logging
import uuid
from collections.abc import Awaitable

from sqlalchemy import update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import LLMCallRow
from app.engine.handlers import Services
from app.llm.contract import LLMCall, LLMResult, LLMUnavailableError

logger = logging.getLogger(__name__)


async def with_cost[T](
    services: Services,
    answer: Awaitable[LLMResult[T]],
    *,
    run_id: uuid.UUID,
    case_id: uuid.UUID | None = None,
    message_id: str | None = None,
) -> LLMResult[T]:
    """Wait for the models, and save what they cost even when no answer was usable."""
    try:
        result = await answer
    except LLMUnavailableError as error:
        await _save(services, error.calls, run_id, case_id, message_id, failed=True)
        raise
    await _save(services, result.calls, run_id, case_id, message_id, failed=False)
    return result


async def give_to_case(
    session: AsyncSession, run_id: uuid.UUID, message_id: str, case_id: uuid.UUID
) -> None:
    """A message is read before its case exists, so that cost moves to the case later."""
    await session.execute(
        update(LLMCallRow)
        .where(LLMCallRow.run_id == run_id, LLMCallRow.message_id == message_id)
        .values(case_id=case_id)
    )


async def _save(
    services: Services,
    calls: list[LLMCall],
    run_id: uuid.UUID,
    case_id: uuid.UUID | None,
    message_id: str | None,
    *,
    failed: bool,
) -> None:
    if not calls:
        return
    try:
        async with services.sessions.begin() as session:
            session.add_all(
                LLMCallRow(
                    run_id=run_id,
                    case_id=case_id,
                    message_id=message_id,
                    failed=failed,
                    **dict(call),
                )
                for call in calls
            )
    except SQLAlchemyError:  # A missing price must never stop a freeze.
        logger.exception("Could not save the cost of %d model calls", len(calls))
