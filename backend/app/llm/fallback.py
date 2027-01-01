"""A safe stand-in with no model behind it.

The backend uses it until the real service is ready, and whenever that service fails.
It never guesses: when a judgement is needed, it says that it is unsure.
"""

import re

from app.llm.contract import (
    AccountRelation,
    AccountReview,
    AccountReviewInput,
    Answer,
    CallerAnswerInput,
    CallerAnswerReading,
    ClosingInput,
    ClosingTexts,
    CompiledDocument,
    Confidence,
    DocumentInput,
    FileInput,
    FileKind,
    FileReading,
    Intent,
    Language,
    LLMResult,
    MessageInput,
    MessageUnderstanding,
    QuestionInput,
    StoryType,
    Verdict,
)

BANGLA_LETTER = re.compile(r"[\u0985-\u09b9]")  # Not the digits: Banglish uses them too
TRANSFER_ID = re.compile(r"\bTX-\d+\b")
NO_MODEL = "No language model was available"

CLOSING_MESSAGE = {
    Language.BANGLA: "আপনার বার্তাটি আমরা দেখেছি। বিস্তারিত জানতে আপনার ব্যাংকে যোগাযোগ করুন।",
    Language.BANGLISH: "Apnar message amra dekhechi. Bistarito jante apnar bank e jogajog korun.",
    Language.ENGLISH: "We have looked into your message. Please contact your bank for details.",
}
NO_ANSWER_MESSAGE = {
    Language.BANGLA: "এই প্রশ্নের উত্তর এখন দিতে পারছি না। আপনার ব্যাংকে যোগাযোগ করুন।",
    Language.BANGLISH: "Ei proshner uttor ekhon dite parchi na. Apnar bank e jogajog korun.",
    Language.ENGLISH: "We can't answer this question right now. Please contact your bank.",
}


class FallbackLLMService:
    async def understand_message(self, message: MessageInput) -> LLMResult[MessageUnderstanding]:
        is_bangla = BANGLA_LETTER.search(message.text) is not None
        return LLMResult(
            output=MessageUnderstanding(
                language=Language.BANGLA if is_bangla else Language.ENGLISH,
                intent=Intent.UNCLEAR,
                story=StoryType.UNKNOWN,
                about=AccountRelation.UNKNOWN,
                summary=f"{NO_MODEL}, so this message was not interpreted.",
                claimed_transfers=TRANSFER_ID.findall(message.text),
                unsure_about=[NO_MODEL],
            )
        )

    async def read_file(self, file: FileInput) -> LLMResult[FileReading]:
        text = file.extracted_text or ""
        return LLMResult(
            output=FileReading(
                kind=FileKind.OTHER if text else FileKind.UNREADABLE,
                text=text,
                transfers=TRANSFER_ID.findall(text),
                unsure_about=[NO_MODEL],
            )
        )

    async def review_account(self, account: AccountReviewInput) -> LLMResult[AccountReview]:
        return LLMResult(
            output=AccountReview(
                verdict=Verdict.UNCLEAR,
                confidence=Confidence.LOW,
                reason=f"{NO_MODEL} to weigh the signals.",
                evidence_ids=[],
                innocent_explanation="Not considered",
                missing=[NO_MODEL],
            )
        )

    async def write_closing(self, closing: ClosingInput) -> LLMResult[ClosingTexts]:
        return LLMResult(
            output=ClosingTexts(
                message_to_caller=" ".join(
                    [CLOSING_MESSAGE[closing.language], *closing.next_steps]
                ),
                report_to_bank=" ".join([f"Outcome: {closing.outcome}.", *closing.bank_facts]),
            )
        )

    async def answer_question(self, question: QuestionInput) -> LLMResult[Answer]:
        return LLMResult(output=Answer(found=False, message=NO_ANSWER_MESSAGE[question.language]))

    async def compile_document(self, document: DocumentInput) -> LLMResult[CompiledDocument]:
        return LLMResult(output=CompiledDocument(document_id=document.id, unsure_about=[NO_MODEL]))

    async def read_caller_answer(self, answer: CallerAnswerInput) -> LLMResult[CallerAnswerReading]:
        return LLMResult(
            output=CallerAnswerReading(
                summary=f"{NO_MODEL}, so this answer was not compared with the records.",
                unsure_about=[NO_MODEL],
            )
        )

    async def close(self) -> None:
        """Nothing to release."""
