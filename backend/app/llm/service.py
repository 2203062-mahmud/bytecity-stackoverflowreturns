"""The real LLM service. Models read and propose; `checks.py` decides what we keep."""

import asyncio

from app.llm.checks import (
    check_answer,
    check_file_reading,
    check_rules,
    check_script,
    check_understanding,
    check_written_text,
    combine_claims,
    combine_reviews,
)
from app.llm.contract import (
    AccountReview,
    AccountReviewInput,
    Answer,
    CallerAnswerInput,
    CallerAnswerReading,
    ClosingInput,
    ClosingTexts,
    CompiledDocument,
    Contract,
    DocumentInput,
    FileInput,
    FileReading,
    Language,
    LLMCall,
    LLMResult,
    LLMUnavailableError,
    MessageInput,
    MessageUnderstanding,
    QuestionInput,
)
from app.llm.gateway import ModelGateway, Reply
from app.llm.prompts.answer_question import answer_question_prompt, source_questions
from app.llm.prompts.compile_document import compile_document_prompt
from app.llm.prompts.prompt import Prompt
from app.llm.prompts.read_caller_answer import caller_answer_prompt, record_questions
from app.llm.prompts.read_file import read_file_prompt
from app.llm.prompts.review_account import VERDICT_QUESTION, review_account_prompt
from app.llm.prompts.understand_message import understand_message_prompt
from app.llm.prompts.write_closing import bank_report_prompt, caller_message_prompt

# Time limits for one attempt. One city minute is 9 real seconds.
LIVE_SECONDS = 10.0
JUDGE_SECONDS = 5.0
SCAN_SECONDS = 15.0
DOCUMENT_SECONDS = 30.0

MAX_SOURCES = 5
LIKELY = 0.5


class WrittenText(Contract):
    text: str


class OpenRouterLLMService:
    """`fast` reads and writes, `strong` weighs evidence, and `judge` gives the second opinion.

    `fast` and `strong` also stand in for each other when one of them fails.
    """

    def __init__(self, gateway: ModelGateway, *, fast: str, strong: str, judge: str) -> None:
        self._gateway = gateway
        self._fast_first = (fast, strong)
        self._strong_first = (strong, fast)
        self._judge_twice = (judge, judge)

    async def close(self) -> None:
        await self._gateway.close()

    # One model reads or writes

    async def understand_message(self, message: MessageInput) -> LLMResult[MessageUnderstanding]:
        reply = await self._gateway.chat(
            understand_message_prompt(message),
            MessageUnderstanding,
            models=self._fast_first,
            seconds=LIVE_SECONDS,
            check=lambda reading: check_understanding(reading, message),
        )
        return _result(reply)

    async def read_file(self, file: FileInput) -> LLMResult[FileReading]:
        reply = await self._gateway.chat(
            read_file_prompt(file),
            FileReading,
            models=self._fast_first,
            seconds=LIVE_SECONDS if file.extracted_text else SCAN_SECONDS,
            check=lambda reading: check_file_reading(reading, file),
        )
        return _result(reply)

    async def compile_document(self, document: DocumentInput) -> LLMResult[CompiledDocument]:
        if not document.text.strip():
            doubt = "The document has no text. Read the scan with read_file first"
            return LLMResult(output=CompiledDocument(document_id=document.id, unsure_about=[doubt]))
        reply = await self._gateway.chat(
            compile_document_prompt(document),
            CompiledDocument,
            models=self._fast_first,
            seconds=DOCUMENT_SECONDS,
            check=lambda compiled: check_rules(compiled, document),
        )
        return _result(reply)

    async def write_closing(self, closing: ClosingInput) -> LLMResult[ClosingTexts]:
        """Two separate requests. The one that writes to the caller never sees the bank's facts."""
        caller_facts = [*closing.caller_facts, *closing.next_steps]
        all_facts = [closing.outcome, *caller_facts, *closing.bank_facts]
        message, report = await asyncio.gather(
            self._write(caller_message_prompt(closing), caller_facts, closing.language),
            self._write(bank_report_prompt(closing), all_facts, Language.ENGLISH),
        )
        calls = message.calls + report.calls
        if message.output is None or report.output is None:
            raise LLMUnavailableError("No usable closing texts", calls)
        texts = ClosingTexts(
            message_to_caller=message.output.text, report_to_bank=report.output.text
        )
        return LLMResult(output=texts, calls=calls)

    async def _write(
        self, prompt: Prompt, facts: list[str], language: Language
    ) -> Reply[WrittenText]:
        def check(written: WrittenText) -> WrittenText:
            check_written_text(written.text, facts)
            check_script(written.text, language)
            return written

        return await self._gateway.chat(
            prompt, WrittenText, models=self._fast_first, seconds=LIVE_SECONDS, check=check
        )

    # The judge narrows the sources, then one model answers

    async def answer_question(self, question: QuestionInput) -> LLMResult[Answer]:
        question, judge_calls = await self._with_best_sources(question)
        reply = await self._gateway.chat(
            answer_question_prompt(question),
            Answer,
            models=self._fast_first,
            seconds=LIVE_SECONDS,
            check=lambda answer: check_answer(answer, question),
        )
        return _result(reply, judge_calls)

    async def _with_best_sources(
        self, question: QuestionInput
    ) -> tuple[QuestionInput, list[LLMCall]]:
        """Without the judge, the model gets every source: slower, but still correct."""
        if len(question.sources) <= MAX_SOURCES:
            return question, []
        reply = await self._gateway.judge(
            "choose_sources",
            question.model_dump(mode="json"),
            source_questions(question),
            models=self._judge_twice,
            seconds=JUDGE_SECONDS,
        )
        if reply.output is None:
            return question, reply.calls
        relevance = reply.output
        best = sorted(question.sources, key=lambda source: relevance[source.id], reverse=True)
        return question.model_copy(update={"sources": best[:MAX_SOURCES]}), reply.calls

    # Two models must agree

    async def review_account(self, account: AccountReviewInput) -> LLMResult[AccountReview]:
        review, second = await asyncio.gather(
            self._gateway.chat(
                review_account_prompt(account),
                AccountReview,
                models=self._strong_first,
                seconds=LIVE_SECONDS,
            ),
            self._gateway.judge(
                "review_account_judge",
                account.model_dump(mode="json"),
                VERDICT_QUESTION,
                models=self._judge_twice,
                seconds=JUDGE_SECONDS,
            ),
        )
        result = _result(review, second.calls)
        second_verdict = second.output["verdict"] if second.output else None
        result.output = combine_reviews(result.output, second_verdict, account)
        return result

    async def read_caller_answer(self, answer: CallerAnswerInput) -> LLMResult[CallerAnswerReading]:
        reading, confirmed = await asyncio.gather(
            self._gateway.chat(
                caller_answer_prompt(answer),
                CallerAnswerReading,
                models=self._strong_first,
                seconds=LIVE_SECONDS,
            ),
            self._confirm_records(answer),
        )
        result = _result(reading, confirmed.calls)
        result.output = combine_claims(result.output, confirmed.output or set(), answer)
        return result

    async def _confirm_records(self, answer: CallerAnswerInput) -> Reply[set[str]]:
        """Which records does the caller's answer describe correctly?"""
        if not answer.records:
            return Reply(set(), [])
        reply = await self._gateway.judge(
            "read_caller_answer_judge",
            answer.model_dump(mode="json"),
            record_questions(answer),
            models=self._judge_twice,
            seconds=JUDGE_SECONDS,
        )
        probabilities = reply.output or {}
        confirmed = {record_id for record_id, yes in probabilities.items() if yes > LIKELY}
        return Reply(confirmed, reply.calls)


def _result[T](reply: Reply[T], other_calls: list[LLMCall] | None = None) -> LLMResult[T]:
    calls = [*(other_calls or []), *reply.calls]
    if reply.output is None:
        raise LLMUnavailableError("No model gave a usable answer", calls)
    return LLMResult(output=reply.output, calls=calls)
