"""Reads messages as soon as they arrive, so that many at once don't wait for each other.

Cases are still handled one at a time and in order. Only the slow part, the model, runs early.
"""

import asyncio
import uuid
from datetime import datetime

from sqlalchemy import select

from app.db.models import Event
from app.db.session import Sessions
from app.engine.model_costs import working_on
from app.llm.contract import LLMService, LLMUnavailableError, MessageInput, MessageUnderstanding
from app.llm.fallback import FallbackLLMService

type Reading = asyncio.Task[MessageUnderstanding]


class ReadAhead:
    def __init__(self, sessions: Sessions, llm: LLMService) -> None:
        self._sessions = sessions
        self._llm = llm
        self._readings: dict[tuple[uuid.UUID, str], Reading] = {}

    async def start(self, run_id: uuid.UUID) -> None:
        """Begin to read every message that waits for its turn."""
        async with self._sessions() as session:
            waiting = await session.scalars(
                select(Event).where(
                    Event.run_id == run_id, Event.kind == "MESSAGE", Event.processed_real.is_(None)
                )
            )
            for event in waiting:
                self._reading(run_id, event.payload)

    async def result(self, run_id: uuid.UUID, message: dict) -> MessageUnderstanding:
        """What the message says. A second attempt at the same event uses the same answer."""
        return await asyncio.shield(self._reading(run_id, message))

    def forget(self, run_id: uuid.UUID) -> None:
        for key in [key for key in self._readings if key[0] == run_id]:
            self._readings.pop(key).cancel()

    def _reading(self, run_id: uuid.UUID, message: dict) -> Reading:
        key = (run_id, message["id"])
        if key not in self._readings:
            with working_on(run_id=run_id, message_id=message["id"]):
                self._readings[key] = asyncio.create_task(read_message(self._llm, message))
        return self._readings[key]


async def read_message(llm: LLMService, payload: dict) -> MessageUnderstanding:
    message = MessageInput(
        text=payload["text"],
        bank=payload["bank"],
        customer_accounts=payload["customer"]["accounts"],
        transfer_ref=payload.get("transfer_ref"),
        sent_at=datetime.fromisoformat(payload["at"]),
    )
    try:
        return (await llm.understand_message(message)).output
    except LLMUnavailableError:
        return (await FallbackLLMService().understand_message(message)).output
