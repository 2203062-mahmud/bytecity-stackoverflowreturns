"""What we keep from the models' answers, and what we refuse."""

from datetime import date, datetime, time

import httpx
import pytest

from app.llm.contract import (
    AccountRelation,
    AccountReview,
    AccountReviewInput,
    Answer,
    BankRecord,
    CallerAnswerInput,
    CallerAnswerReading,
    ChannelRule,
    CheckedClaim,
    ClaimStatus,
    ClosingInput,
    CompiledDocument,
    Confidence,
    DocumentInput,
    EvidenceItem,
    FileInput,
    FileKind,
    FileReading,
    Intent,
    Language,
    LLMUnavailableError,
    MessageInput,
    MessageUnderstanding,
    QuestionInput,
    RequiredEvidence,
    RuleAction,
    RulePolicy,
    Signal,
    SignalDirection,
    Source,
    SourceKind,
    StoryType,
    TransferDirection,
    Verdict,
)
from app.llm.service import WrittenText
from tests.llm.openrouter import (
    FAST,
    JUDGE,
    STRONG,
    FakeOpenRouter,
    chat_answer,
    judge_answer,
)

NOW = datetime.fromisoformat("2027-01-01T23:10:00+06:00")
DOWN = httpx.Response(503)


# Understand a message


async def understand(text: str) -> MessageUnderstanding:
    reading = MessageUnderstanding(
        language=Language.BANGLISH,
        intent=Intent.THEFT_REPORT,
        story=StoryType.UNAUTHORISED,
        about=AccountRelation.OWN,
        summary="Money left the account.",
        claimed_amounts=[5000, -5000, 0],
        claimed_transfers=["TX-12", "TX-999"],
        claimed_accounts=["DW-1"],
    )
    router = FakeOpenRouter({FAST: [chat_answer(reading)]})
    message = MessageInput(text=text, bank="BCB", customer_accounts=["DW-1"], sent_at=NOW)
    return (await router.service().understand_message(message)).output


@pytest.mark.parametrize(
    ("text", "language"),
    [("আমার ৫০০০ টাকা নাই", Language.BANGLA), ("amar ৫০০০ taka nai", Language.BANGLISH)],
)
async def test_bangla_letters_decide_the_language_but_bangla_digits_do_not(text, language):
    assert (await understand(text)).language is language


async def test_ids_that_the_message_does_not_mention_are_dropped():
    output = await understand("amar 5000 taka nai, TX-12")
    assert output.claimed_amounts == [5000]
    assert output.claimed_transfers == ["TX-12"]
    assert output.claimed_accounts == []


async def test_without_any_usable_answer_the_error_holds_every_call():
    router = FakeOpenRouter({FAST: [DOWN], STRONG: [DOWN]})
    message = MessageInput(text="Hello", bank="BCB", customer_accounts=[], sent_at=NOW)
    with pytest.raises(LLMUnavailableError) as error:
        await router.service().understand_message(message)
    assert [call.model for call in error.value.calls] == [FAST, STRONG]


# Read a file


@pytest.mark.parametrize(("text", "sends_pdf"), [("Paid in TX-1", False), (None, True)])
async def test_only_a_scan_is_sent_as_a_pdf(text, sends_pdf):
    reading = FileReading(kind=FileKind.RECEIPT, text="Paid in TX-1", transfers=["TX-1", "TX-2"])
    router = FakeOpenRouter({FAST: [chat_answer(reading)]})
    file = FileInput(name="receipt.pdf", content=b"%PDF", extracted_text=text)
    output = (await router.service().read_file(file)).output
    assert output.transfers == ["TX-1"]
    content = router.requests[0]["messages"][1]["content"]
    assert isinstance(content, list) is sends_pdf


# Weigh an account

SUSPICIOUS = [
    Signal(name=name, direction=SignalDirection.SUSPICIOUS, detail="…")
    for name in ("FAST_PASS_THROUGH", "ABOVE_OWN_PAST")
]
ACCOUNT = AccountReviewInput(
    account_id="DW-1",
    account_type="PERSONAL",
    bank="DOEL",
    stolen_amount_received=1000,
    report_summary="Money left without permission.",
    signals=SUSPICIOUS,
    evidence=[EvidenceItem(id="T-1", description="1000 Tk arrived")],
)


def review(verdict: Verdict, evidence_ids: list[str]) -> httpx.Response:
    return chat_answer(
        AccountReview(
            verdict=verdict,
            confidence=Confidence.HIGH,
            reason="Because.",
            evidence_ids=evidence_ids,
            innocent_explanation="None found.",
        )
    )


@pytest.mark.parametrize("verdict", [Verdict.INVOLVED, Verdict.INNOCENT])
async def test_a_verdict_stands_when_both_models_agree(verdict):
    router = FakeOpenRouter(
        {
            STRONG: [review(verdict, ["T-1", "T-404"])],
            JUDGE: [judge_answer({"verdict": verdict.value})],
        }
    )
    result = await router.service().review_account(ACCOUNT)
    assert result.output.verdict is verdict
    assert result.output.evidence_ids == ["T-1"]
    assert sorted(call.model for call in result.calls) == [JUDGE, STRONG]


@pytest.mark.parametrize(
    ("evidence_ids", "judge"),
    [
        (["T-1"], [judge_answer({"verdict": "INNOCENT"})]),
        (["T-1"], [judge_answer({"verdict": "UNCLEAR"})]),
        (["T-1"], [DOWN, DOWN]),
        (["T-1"], [judge_answer({"verdict": "GUILTY"}), judge_answer({"other": "INVOLVED"})]),
        (["T-404"], [judge_answer({"verdict": "INVOLVED"})]),
    ],
    ids=["disagrees", "unsure", "judge down", "judge answers nonsense", "invented evidence"],
)
async def test_an_account_is_not_called_involved_on_one_opinion(evidence_ids, judge):
    router = FakeOpenRouter({STRONG: [review(Verdict.INVOLVED, evidence_ids)], JUDGE: judge})
    output = (await router.service().review_account(ACCOUNT)).output
    assert output.verdict is Verdict.UNCLEAR
    assert output.confidence is Confidence.LOW
    assert output.missing


async def test_one_signal_never_makes_an_account_involved():
    router = FakeOpenRouter(
        {
            STRONG: [review(Verdict.INVOLVED, ["T-1"])],
            JUDGE: [judge_answer({"verdict": "INVOLVED"})],
        }
    )
    one_signal = ACCOUNT.model_copy(update={"signals": SUSPICIOUS[:1]})
    output = (await router.service().review_account(one_signal)).output
    assert output.verdict is Verdict.UNCLEAR


# Compare a caller's answer with the records


def caller_answer() -> CallerAnswerInput:
    record = {"at": NOW, "direction": TransferDirection.OUT, "amount": 500, "other": "DW-1"}
    return CallerAnswerInput(
        info="RECENT_ACTIVITY",
        text="I paid 500 for lunch",
        asked_at=NOW,
        records=[BankRecord(id="TX-1", **record), BankRecord(id="TX-2", **record)],
    )


def claims(status: ClaimStatus, record_ids: list[str]) -> httpx.Response:
    claim = CheckedClaim(claim="Paid 500 for lunch", status=status, record_ids=record_ids)
    return chat_answer(CallerAnswerReading(summary="One claim.", claims=[claim]))


async def test_a_claim_is_supported_when_both_models_name_the_record():
    router = FakeOpenRouter(
        {
            STRONG: [claims(ClaimStatus.SUPPORTED, ["TX-1", "TX-2", "TX-404"])],
            JUDGE: [judge_answer({"TX-1": 0.9, "TX-2": 0.1})],
        }
    )
    [claim] = (await router.service().read_caller_answer(caller_answer())).output.claims
    assert claim.status is ClaimStatus.SUPPORTED
    assert claim.record_ids == ["TX-1"]


@pytest.mark.parametrize(
    ("record_ids", "judge"),
    [
        (["TX-1"], [judge_answer({"TX-1": 0.2, "TX-2": 0.9})]),
        (["TX-1"], [DOWN, DOWN]),
        (["TX-404"], [judge_answer({"TX-1": 0.9, "TX-2": 0.9})]),
        ([], [judge_answer({"TX-1": 0.9, "TX-2": 0.9})]),
    ],
    ids=["judge disagrees", "judge down", "invented record", "no record named"],
)
async def test_a_claim_is_not_supported_on_one_opinion(record_ids, judge):
    router = FakeOpenRouter({STRONG: [claims(ClaimStatus.SUPPORTED, record_ids)], JUDGE: judge})
    output = (await router.service().read_caller_answer(caller_answer())).output
    assert output.claims[0].status is ClaimStatus.NOT_FOUND
    assert output.claims[0].record_ids == []
    assert output.unsure_about


# Write the closing texts

CLOSING = ClosingInput(
    language=Language.ENGLISH,
    outcome="PARTIAL",
    caller_facts=["12,000 Tk is frozen"],
    bank_facts=["DW-7 is suspected"],
)


async def test_the_model_that_writes_to_the_caller_never_sees_bank_facts():
    router = FakeOpenRouter(
        {
            FAST: [
                chat_answer(WrittenText(text="12,000 Tk is frozen.")),
                chat_answer(WrittenText(text="12000 Tk frozen. DW-7 is suspected.")),
            ]
        }
    )
    output = (await router.service().write_closing(CLOSING)).output
    assert output.message_to_caller == "12,000 Tk is frozen."
    assert "DW-7" in output.report_to_bank
    assert "DW-7" not in str(router.requests[0])
    assert "DW-7" in str(router.requests[1])


async def test_an_invented_amount_never_reaches_the_caller():
    invented = chat_answer(WrittenText(text="You will get 99,000 Tk."))
    good = chat_answer(WrittenText(text="12,000 Tk is frozen."))
    router = FakeOpenRouter({FAST: [invented, good], STRONG: [good]})
    output = (await router.service().write_closing(CLOSING)).output
    assert "99,000" not in output.message_to_caller


# Answer a question


def question(source_count: int) -> QuestionInput:
    sources = [
        Source(id=f"D-{n}", kind=SourceKind.BANK_DOCUMENT, title="Hours", text="10 to 4")
        for n in range(source_count)
    ]
    return QuestionInput(
        text="When are you open?",
        language=Language.ENGLISH,
        bank="BCB",
        asked_at=NOW,
        sources=sources,
    )


async def test_the_judge_picks_the_best_sources_when_there_are_many():
    relevance = {f"D-{n}": n / 10 for n in range(8)}
    answer = Answer(found=True, message="10 to 4.", source_ids=["D-7", "D-0"])
    router = FakeOpenRouter({JUDGE: [judge_answer(relevance)], FAST: [chat_answer(answer)]})
    result = await router.service().answer_question(question(8))
    assert result.output.source_ids == ["D-7"]
    assert "D-3" in str(router.requests[1])
    assert "D-2" not in str(router.requests[1])
    assert [call.model for call in result.calls] == [JUDGE, FAST]


async def test_an_answer_without_a_real_source_is_refused():
    invented = chat_answer(Answer(found=True, message="Always.", source_ids=["D-404"]))
    honest = chat_answer(Answer(found=False, message="We don't know."))
    router = FakeOpenRouter({FAST: [invented], STRONG: [honest]})
    output = (await router.service().answer_question(question(1))).output
    assert output.found is False


# Turn a document into rules


def document(text: str) -> DocumentInput:
    return DocumentInput(
        id="XX-M01", issuer="BCB", title="Freezes", effective=date(2026, 1, 1), text=text
    )


async def compile_one(rule: RulePolicy, text: str) -> CompiledDocument:
    compiled = CompiledDocument(document_id="XX-M01", policies=[rule])
    router = FakeOpenRouter({FAST: [chat_answer(compiled)]})
    return (await router.service().compile_document(document(text))).output


def freeze_rule(**details) -> RulePolicy:
    values = {"basis": "XX-M01", "required_evidence": [RequiredEvidence.TRACE], **details}
    return RulePolicy(action=RuleAction.FREEZE, section="1", **values)


async def test_an_amount_that_the_document_does_not_contain_is_pointed_out():
    rule = freeze_rule(amount_up_to=50000, max_per_request=70000)
    output = await compile_one(rule, "সর্বোচ্চ ৫০,০০০ টাকা")
    assert output.policies == [rule]
    assert output.unsure_about == ["70000 Tk is not written in digits in the document"]


@pytest.mark.parametrize(
    "rule",
    [freeze_rule(required_evidence=[]), freeze_rule(basis="XX-M02")],
    ids=["names no evidence", "belongs to another document"],
)
async def test_a_rule_that_does_not_stand_on_this_document_is_left_out(rule):
    output = await compile_one(rule, "Release mistakes quickly.")
    assert output.policies == []
    assert output.unsure_about


@pytest.mark.parametrize(
    ("may_split", "up_to", "per_request"), [(True, None, 50000), (False, 50000, None)]
)
async def test_a_limit_given_twice_is_kept_once(may_split, up_to, per_request):
    rule = freeze_rule(amount_up_to=50000, max_per_request=50000, may_split=may_split)
    [kept] = (await compile_one(rule, "Up to 50,000 Tk")).policies
    assert (kept.amount_up_to, kept.max_per_request) == (up_to, per_request)


async def test_channel_times_are_city_times_without_a_time_zone():
    rule = {"channel": "LATE", "section": "1"}
    rule |= {"from_time": "22:00:00Z", "until_time": "05:00:00Z"}
    compiled = CompiledDocument(document_id="XX-M01", channel_rules=[ChannelRule(**rule)])
    router = FakeOpenRouter({FAST: [chat_answer(compiled)]})
    output = (await router.service().compile_document(document("From 10 PM to 5 AM"))).output
    assert output.channel_rules[0].from_time == time(22, 0)
    assert output.channel_rules[0].until_time == time(5, 0)


async def test_a_document_without_text_costs_nothing():
    router = FakeOpenRouter({})
    result = await router.service().compile_document(document(" "))
    assert result.calls == []
    assert result.output.unsure_about
