"""Stores what each model request cost, and which case or message it was for."""

import uuid
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from types import MappingProxyType
from typing import Any

from app.db.models import LLMCallRow
from app.db.session import Sessions
from app.llm.contract import LLMCall, LLMService, LLMUnavailableError

_work: ContextVar[Mapping[str, Any]] = ContextVar("work", default=MappingProxyType({}))


@contextmanager
def working_on(**ids: uuid.UUID | str | None) -> Iterator[None]:
    """Model requests in this block belong to these ids: `run_id`, `case_id` or `message_id`."""
    token = _work.set(_work.get() | ids)
    try:
        yield
    finally:
        _work.reset(token)


class RecordingLLMService:
    """Passes every request on to the real service, and stores its cost."""

    def __init__(self, llm: LLMService, sessions: Sessions) -> None:
        self._llm = llm
        self._sessions = sessions

    async def close(self) -> None:
        await self._llm.close()

    def __getattr__(self, name: str):
        method = getattr(self._llm, name)

        async def recorded(question):
            try:
                result = await method(question)
            except LLMUnavailableError as error:
                await self._save(error.calls, failed=True)
                raise
            await self._save(result.calls, failed=False)
            return result

        return recorded

    async def _save(self, calls: list[LLMCall], *, failed: bool) -> None:
        work = _work.get()
        if not calls or "run_id" not in work:
            return
        async with self._sessions.begin() as session:
            session.add_all(
                LLMCallRow(**work, **call.model_dump(), failed=failed) for call in calls
            )
