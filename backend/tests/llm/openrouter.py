"""A stand-in for OpenRouter, so that the tests cost nothing and never use the network."""

import json
from collections.abc import Callable
from typing import Any

import httpx
from pydantic import BaseModel

from app.llm.gateway import ModelGateway
from app.llm.service import OpenRouterLLMService

FAST, STRONG, JUDGE = "fast", "strong", "judge"

type Answer = httpx.Response | Exception


def chat_answer(output: BaseModel | str) -> httpx.Response:
    content = output if isinstance(output, str) else output.model_dump_json()
    usage = {"prompt_tokens": 100, "completion_tokens": 20, "cost": 0.001}
    return httpx.Response(
        200, json={"choices": [{"message": {"content": content}}], "usage": usage}
    )


def judge_answer(answers: dict[str, str | float]) -> httpx.Response:
    body = {
        name: {"choice": answer} if isinstance(answer, str) else {"noul": answer}
        for name, answer in answers.items()
    }
    usage = {"input_tokens": 50, "output_tokens": 0, "cost": 0.0001}
    return httpx.Response(200, json={"answers": body, "usage": usage})


class FakeOpenRouter:
    """Gives each model its prepared answers, in order, and remembers every request."""

    def __init__(self, answers: dict[str, list[Answer]]) -> None:
        self._answers = {model: list(prepared) for model, prepared in answers.items()}
        self.requests: list[dict[str, Any]] = []

    def _answer(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        self.requests.append(body)
        answer = self._answers[body["model"]].pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    @property
    def models_used(self) -> list[str]:
        return [request["model"] for request in self.requests]

    def gateway(self, handler: Callable | None = None) -> ModelGateway:
        transport = httpx.MockTransport(handler or self._answer)
        return ModelGateway("http://llm/api/v1", "secret-key", transport=transport)

    def service(self) -> OpenRouterLLMService:
        return OpenRouterLLMService(self.gateway(), fast=FAST, strong=STRONG, judge=JUDGE)
