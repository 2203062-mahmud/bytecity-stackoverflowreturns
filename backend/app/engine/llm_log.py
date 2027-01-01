"""Saves every language-model attempt, so the portal can show cost and failures."""

from contextvars import ContextVar
from uuid import UUID

from app.db.models import LlmCall
from app.db.session import Sessions
from app.llm.contract import LLMCall, LLMResult, LLMService, LLMUnavailableError

_run_id: ContextVar[UUID | None] = ContextVar("llm_run_id", default=None)
_case_id: ContextVar[UUID | None] = ContextVar("llm_case_id", default=None)

# Used only when the provider omits a cost. The portal labels these as estimates.
_INPUT_USD_PER_TOKEN = 0.15 / 1_000_000
_OUTPUT_USD_PER_TOKEN = 0.60 / 1_000_000


def bind_run(run_id: UUID | None) -> None:
    _run_id.set(run_id)


def bind_case(case_id: UUID | None) -> None:
    _case_id.set(case_id)


def estimated_cost(call: LLMCall) -> float:
    if call.cost_usd:
        return call.cost_usd
    return call.input_tokens * _INPUT_USD_PER_TOKEN + call.output_tokens * _OUTPUT_USD_PER_TOKEN


class RecordingLLM:
    """Passes every call through, then stores the attempts."""

    def __init__(self, inner: LLMService, sessions: Sessions) -> None:
        self._inner = inner
        self._sessions = sessions

    async def close(self) -> None:
        close = getattr(self._inner, "close", None)
        if close:
            await close()

    async def understand_message(self, message):
        return await self._call("understand_message", message)

    async def read_file(self, file):
        return await self._call("read_file", file)

    async def review_account(self, account):
        return await self._call("review_account", account)

    async def write_closing(self, closing):
        return await self._call("write_closing", closing)

    async def answer_question(self, question):
        return await self._call("answer_question", question)

    async def compile_document(self, document):
        return await self._call("compile_document", document)

    async def read_caller_answer(self, answer):
        return await self._call("read_caller_answer", answer)

    async def _call(self, name: str, payload):
        method = getattr(self._inner, name)
        try:
            result: LLMResult = await method(payload)
        except LLMUnavailableError as error:
            await self._save(error.calls, failed=True)
            raise
        await self._save(result.calls, failed=False)
        return result

    async def _save(self, calls: list[LLMCall], *, failed: bool) -> None:
        if not calls:
            return
        run_id = _run_id.get()
        case_id = _case_id.get()
        async with self._sessions.begin() as session:
            for call in calls:
                session.add(
                    LlmCall(
                        run_id=run_id,
                        case_id=case_id,
                        purpose=call.purpose,
                        model=call.model,
                        input_tokens=call.input_tokens,
                        output_tokens=call.output_tokens,
                        cost_usd=estimated_cost(call),
                        duration_ms=call.duration_ms,
                        failed=failed,
                    )
                )
