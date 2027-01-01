"""The only code that calls OpenRouter: requests, time limits, second attempts and cost."""

import asyncio
import base64
import logging
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass

import httpx
from pydantic import BaseModel

from app.llm.contract import LLMCall
from app.llm.prompts.prompt import Prompt
from app.llm.schema import Json, strict_schema

logger = logging.getLogger(__name__)

MAX_OUTPUT_TOKENS = 6000
MAX_WAIT_SECONDS = 2.0
BAD_KEY_OR_NO_CREDIT = (401, 402)
# While the provider doesn't answer, every request would wait for its full time limit. So after a
# few in a row, give up at once for a while. The callers then use their fallback.
SILENT_BEFORE_PAUSE = 3
PAUSE_SECONDS = 30.0


@dataclass(frozen=True)
class Reply[T]:
    """`output` is None when no attempt gave a usable answer. `calls` holds every attempt."""

    output: T | None
    calls: list[LLMCall]


class ModelGateway:
    def __init__(
        self, base_url: str, key: str, *, transport: httpx.AsyncBaseTransport | None = None
    ) -> None:
        self._http = httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            headers={"Authorization": f"Bearer {key}"},
            timeout=None,  # Each attempt has its own limit for the whole request.
            transport=transport,
        )
        self._silent = 0  # Requests in a row that got no answer
        self._paused_until = 0.0

    async def close(self) -> None:
        await self._http.aclose()

    async def chat[T: BaseModel](
        self,
        prompt: Prompt,
        output_type: type[T],
        *,
        models: Sequence[str],
        seconds: float,
        check: Callable[[T], T] | None = None,
    ) -> Reply[T]:
        """Ask for an `output_type`. `check` cleans the answer, or refuses it with a ValueError."""

        def read(body: Json) -> T:
            answer = output_type.model_validate_json(body["choices"][0]["message"]["content"])
            return check(answer) if check else answer

        request = {
            "messages": _messages(prompt),
            "max_tokens": MAX_OUTPUT_TOKENS,
            "reasoning": {"effort": "low"},
            # Without "sort", a slow provider can take longer than a live call may.
            "provider": {"require_parameters": True, "sort": "latency"},
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": output_type.__name__,
                    "strict": True,
                    "schema": strict_schema(output_type),
                },
            },
        }
        return await self._first_usable(
            "/chat/completions", request, read, prompt.purpose, models, seconds
        )

    async def judge(
        self, purpose: str, state: Json, questions: Json, *, models: Sequence[str], seconds: float
    ) -> Reply[Json]:
        """Ask a decision model. Returns the choice or the probability for each question."""

        def read(body: Json) -> Json:
            return {
                name: _read_judgement(question, body["answers"][name])
                for name, question in questions.items()
            }

        request = {"state": state, "questions": questions}
        return await self._first_usable("/decisions", request, read, purpose, models, seconds)

    async def _first_usable[T](
        self,
        path: str,
        request: Json,
        read: Callable[[Json], T],
        purpose: str,
        models: Sequence[str],
        seconds: float,
    ) -> Reply[T]:
        """Try each model once, in order, until one gives an answer that `read` accepts."""
        calls: list[LLMCall] = []
        wait = 0.0
        for model in models:
            if time.monotonic() < self._paused_until:
                break
            await asyncio.sleep(wait)
            started = time.monotonic()
            response = await self._post(path, _for_model(model, request), seconds)
            body = _json_object(response)
            call = _record(purpose, model, body, time.monotonic() - started)
            calls.append(call)

            output, problem = _read_answer(response, body, read)
            if output is not None:
                return Reply(output, calls)
            _log_failure(call, problem)
            if response is not None and response.status_code in BAD_KEY_OR_NO_CREDIT:
                break
            wait = _requested_wait(response)
        return Reply(None, calls)

    async def _post(self, path: str, request: Json, seconds: float) -> httpx.Response | None:
        """None means no answer in time, or no connection."""
        try:
            async with asyncio.timeout(seconds):
                response = await self._http.post(path, json=request)
        except (TimeoutError, httpx.TransportError):
            self._silent += 1
            if self._silent >= SILENT_BEFORE_PAUSE:
                self._paused_until = time.monotonic() + PAUSE_SECONDS
                self._silent = 0
                logger.warning("The models don't answer. Using the fallback for a while")
            return None
        self._silent = 0
        return response


def _for_model(model: str, request: Json) -> Json:
    """DeepSeek's reasoning often took longer than a live call may."""
    if "reasoning" in request and model.startswith("deepseek/"):
        request = {**request, "reasoning": {"enabled": False}}
    return {**request, "model": model}


def _messages(prompt: Prompt) -> list[Json]:
    content: str | list[Json] = prompt.data_text
    if prompt.pdf is not None:
        data = base64.b64encode(prompt.pdf).decode()
        file = {"filename": "file.pdf", "file_data": f"data:application/pdf;base64,{data}"}
        content = [{"type": "text", "text": prompt.data_text}, {"type": "file", "file": file}]
    return [
        {"role": "system", "content": prompt.system_text},
        {"role": "user", "content": content},
    ]


def _read_answer[T](
    response: httpx.Response | None, body: Json, read: Callable[[Json], T]
) -> tuple[T | None, str]:
    """The answer, or None and the reason why we can't use it."""
    if response is None:
        return None, "NO_ANSWER"
    if not response.is_success:
        return None, str(response.status_code)
    try:
        return read(body), ""
    except (KeyError, IndexError, TypeError, ValueError) as error:
        # The error's text may quote the answer, so name only its type.
        return None, type(error).__name__


def _read_judgement(question: Json, answer: Json) -> str | float:
    """A `noul` question is answered with the probability that the answer is yes."""
    if question["type"] == "noul":
        return float(answer["noul"])
    if answer["choice"] not in question["criteria"]:
        raise ValueError("The judge chose something that wasn't offered")
    return answer["choice"]


def _json_object(response: httpx.Response | None) -> Json:
    if response is None:
        return {}
    try:
        body = response.json()
    except ValueError:
        return {}
    return body if isinstance(body, dict) else {}


def _record(purpose: str, model: str, body: Json, seconds: float) -> LLMCall:
    """A request that got no answer may still cost something. We can't know, so it counts as 0."""
    usage = body.get("usage") or {}
    return LLMCall(
        purpose=purpose,
        model=body.get("model") or model,
        input_tokens=usage.get("prompt_tokens") or usage.get("input_tokens") or 0,
        output_tokens=usage.get("completion_tokens") or usage.get("output_tokens") or 0,
        cost_usd=usage.get("cost") or 0,
        duration_ms=round(seconds * 1000),
    )


def _requested_wait(response: httpx.Response | None) -> float:
    """How long the provider asks us to wait. 0 when that is longer than we can afford."""
    try:
        wait = float(response.headers["Retry-After"]) if response is not None else 0
    except (KeyError, ValueError):
        return 0
    return wait if 0 < wait <= MAX_WAIT_SECONDS else 0


def _log_failure(call: LLMCall, reason: str) -> None:
    logger.warning(
        "%s: %s failed after %d ms: %s", call.purpose, call.model, call.duration_ms, reason
    )
