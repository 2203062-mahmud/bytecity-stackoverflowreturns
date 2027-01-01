from datetime import date, datetime

import pytest

from app.config import Settings
from app.llm import create_llm_service
from app.llm.contract import (
    AccountReviewInput,
    BankRecord,
    CallerAnswerInput,
    ClosingInput,
    DocumentInput,
    FileInput,
    FileKind,
    Intent,
    Language,
    MessageInput,
    QuestionInput,
    TransferDirection,
    Verdict,
)
from app.llm.fallback import FallbackLLMService
from app.llm.service import OpenRouterLLMService

NOW = datetime.fromisoformat("2027-01-01T23:10:00+06:00")


def message(text: str) -> MessageInput:
    return MessageInput(text=text, bank="BCB", customer_accounts=[], sent_at=NOW)


@pytest.mark.parametrize(
    ("key", "judge", "service"),
    [
        ("key", "judge", OpenRouterLLMService),
        ("", "judge", FallbackLLMService),
        ("key", "", FallbackLLMService),
    ],
)
def test_the_real_service_needs_a_key_and_every_model(key, judge, service):
    settings = Settings(
        city_url="http://city",
        city_key="city-key",
        database_url="postgresql://localhost/none",
        llm_api_key=key,
        llm_model_fast="fast",
        llm_model_strong="strong",
        llm_model_judge=judge,
    )
    assert isinstance(create_llm_service(settings), service)


async def test_message_is_left_unclear_but_ids_are_found():
    result = await FallbackLLMService().understand_message(message("taka nai! TX-123 dekhen"))
    assert result.output.intent is Intent.UNCLEAR
    assert result.output.claimed_transfers == ["TX-123"]
    assert result.calls == []


async def test_bangla_is_recognised():
    result = await FallbackLLMService().understand_message(message("আমার টাকা চুরি হয়েছে"))
    assert result.output.language is Language.BANGLA


async def test_scan_is_unreadable_without_a_model():
    result = await FallbackLLMService().read_file(FileInput(name="scan.pdf", content=b"%PDF"))
    assert result.output.kind is FileKind.UNREADABLE


async def test_account_is_never_called_involved_without_a_model():
    account = AccountReviewInput(
        account_id="A-1",
        account_type="PERSONAL",
        bank="BCB",
        stolen_amount_received=1000,
        report_summary="",
        signals=[],
        evidence=[],
    )
    result = await FallbackLLMService().review_account(account)
    assert result.output.verdict is Verdict.UNCLEAR


async def test_bank_facts_do_not_reach_the_caller():
    closing = ClosingInput(
        language=Language.ENGLISH, outcome="LOST", caller_facts=[], bank_facts=["Secret fact."]
    )
    texts = (await FallbackLLMService().write_closing(closing)).output
    assert "Secret fact." in texts.report_to_bank
    assert "Secret fact." not in texts.message_to_caller


async def test_question_gets_an_honest_reply():
    question = QuestionInput(
        text="?", language=Language.BANGLISH, bank="NEON", asked_at=NOW, sources=[]
    )
    answer = (await FallbackLLMService().answer_question(question)).output
    assert not answer.found
    assert answer.message


async def test_document_without_a_model_gives_no_rules():
    document = DocumentInput(
        id="D-1", issuer="BCB", title="", effective=date(2026, 1, 1), text="Freeze everything"
    )
    compiled = (await FallbackLLMService().compile_document(document)).output
    assert compiled.policies == []
    assert compiled.unsure_about


async def test_no_claim_is_supported_without_a_model():
    answer = CallerAnswerInput(
        info="RECENT_ACTIVITY",
        text="I paid 500 for lunch",
        asked_at=NOW,
        records=[
            BankRecord(id="TX-1", at=NOW, direction=TransferDirection.OUT, amount=500, other="DW-1")
        ],
    )
    reading = (await FallbackLLMService().read_caller_answer(answer)).output
    assert reading.claims == []
    assert reading.unsure_about
