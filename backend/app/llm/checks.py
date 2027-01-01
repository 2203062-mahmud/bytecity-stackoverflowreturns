"""Checks on what the models said. Code has the last word, and never trusts an id or a number."""

import re

from app.llm.contract import (
    AccountReview,
    AccountReviewInput,
    Answer,
    CallerAnswerInput,
    CallerAnswerReading,
    CheckedClaim,
    ClaimStatus,
    CompiledDocument,
    Confidence,
    DocumentInput,
    FileInput,
    FileReading,
    Language,
    MessageInput,
    MessageUnderstanding,
    QuestionInput,
    Verdict,
)

BANGLA_LETTER = re.compile(r"[\u0980-\u09ff]")
BANGLA_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
COMMA_IN_NUMBER = re.compile(r"(?<=\d),(?=\d)")
ID_OR_NUMBER = re.compile(r"[A-Z]+-[A-Z]*\d+|\d+")


# Reading ids and numbers in a text


def normalise(text: str) -> str:
    """Capital letters, Latin digits, and no commas inside numbers."""
    return COMMA_IN_NUMBER.sub("", text.translate(BANGLA_DIGITS)).upper()


def ids_and_numbers(text: str) -> set[str]:
    return set(ID_OR_NUMBER.findall(normalise(text)))


def mentions(text: str, wanted_id: str) -> bool:
    """Is this id in the text? People write `TX-12`, `tx 12` or `TX১২` for the same id."""
    parts = re.findall(r"[A-Z]+|\d+", normalise(wanted_id))
    if not parts:
        return False
    pattern = r"[\s-]*".join(parts)
    return re.search(rf"(?<![A-Z0-9]){pattern}(?!\d)", normalise(text)) is not None


# One check for each method


def check_understanding(
    reading: MessageUnderstanding, message: MessageInput
) -> MessageUnderstanding:
    text = f"{message.text}\n{message.transfer_ref or ''}"
    is_bangla = BANGLA_LETTER.search(message.text) is not None
    return reading.model_copy(
        update={
            "language": Language.BANGLA if is_bangla else reading.language,
            "claimed_amounts": _positive(reading.claimed_amounts),
            "claimed_transfers": _mentioned(reading.claimed_transfers, text),
            "claimed_accounts": _mentioned(reading.claimed_accounts, text),
        }
    )


def check_file_reading(reading: FileReading, file: FileInput) -> FileReading:
    """A scan has no text of its own, so its ids are compared with what the model read."""
    text = file.extracted_text or reading.text
    return reading.model_copy(
        update={
            "text": text,
            "amounts": _positive(reading.amounts),
            "transfers": _mentioned(reading.transfers, text),
            "accounts": _mentioned(reading.accounts, text),
        }
    )


def check_written_text(text: str, facts: list[str]) -> None:
    """Refuse a text with an id or a number that isn't in the facts it was written from."""
    if not text.strip():
        raise ValueError("The text is empty")
    if ids_and_numbers(text) - ids_and_numbers("\n".join(facts)):
        raise ValueError("The text has an id or a number that isn't in the facts")


def check_answer(answer: Answer, question: QuestionInput) -> Answer:
    known = {source.id for source in question.sources}
    source_ids = _known(answer.source_ids, known)
    if answer.found and not source_ids:
        raise ValueError("The answer names no source that we supplied")
    return answer.model_copy(update={"source_ids": source_ids if answer.found else []})


def check_rules(compiled: CompiledDocument, document: DocumentInput) -> CompiledDocument:
    """Cite the right document, and mark every amount that the text doesn't contain in digits."""
    amounts = {
        amount
        for rule in compiled.policies
        for amount in (rule.amount_above, rule.amount_up_to, rule.max_per_request)
        if amount is not None
    }
    written = ids_and_numbers(document.text)
    doubts = [
        f"{amount} Tk is not written in digits in the document"
        for amount in sorted(amounts)
        if str(amount) not in written
    ]
    return compiled.model_copy(
        update={
            "document_id": document.id,
            "policies": [
                rule.model_copy(update={"basis": document.id}) for rule in compiled.policies
            ],
            "unsure_about": [*compiled.unsure_about, *doubts],
        }
    )


# Judgements that need two models


def combine_reviews(
    review: AccountReview, second_verdict: str | None, account: AccountReviewInput
) -> AccountReview:
    """Keep the verdict only when both models agree and it rests on evidence we supplied."""
    known_evidence = {item.id for item in account.evidence}
    known_corrections = {item.id for item in account.corrections}
    review = review.model_copy(
        update={
            "evidence_ids": _known(review.evidence_ids, known_evidence),
            "correction_ids": _known(review.correction_ids, known_corrections),
        }
    )
    if review.verdict is Verdict.UNCLEAR:
        return review
    if second_verdict is None:
        return _unclear(review, "The second model gave no verdict to compare with")
    if second_verdict != review.verdict:
        return _unclear(review, f"Two models disagreed: {review.verdict} and {second_verdict}")
    if not review.evidence_ids:
        return _unclear(review, "The verdict named no evidence from the records")
    return review


def _unclear(review: AccountReview, why: str) -> AccountReview:
    return review.model_copy(
        update={
            "verdict": Verdict.UNCLEAR,
            "confidence": Confidence.LOW,
            "missing": [*review.missing, why],
        }
    )


def combine_claims(
    reading: CallerAnswerReading, confirmed_ids: set[str], answer: CallerAnswerInput
) -> CallerAnswerReading:
    """A claim stays supported only by a real record that the second model confirmed too."""
    known_ids = {record.id for record in answer.records}
    claims = [_check_claim(claim, known_ids, confirmed_ids) for claim in reading.claims]
    doubts = [
        f"Only one model found support for: {before.claim}"
        for before, after in zip(reading.claims, claims, strict=True)
        if before.status is ClaimStatus.SUPPORTED and after.status is not ClaimStatus.SUPPORTED
    ]
    return reading.model_copy(
        update={"claims": claims, "unsure_about": [*reading.unsure_about, *doubts]}
    )


def _check_claim(claim: CheckedClaim, known_ids: set[str], confirmed_ids: set[str]) -> CheckedClaim:
    allowed = known_ids & confirmed_ids if claim.status is ClaimStatus.SUPPORTED else known_ids
    record_ids = _known(claim.record_ids, allowed)
    status = claim.status if record_ids else ClaimStatus.NOT_FOUND
    return claim.model_copy(update={"status": status, "record_ids": record_ids})


# Small helpers


def _positive(amounts: list[int]) -> list[int]:
    return [amount for amount in amounts if amount > 0]


def _known(ids: list[str], known: set[str]) -> list[str]:
    return [item for item in ids if item in known]


def _mentioned(ids: list[str], text: str) -> list[str]:
    return [item for item in ids if mentions(text, item)]
