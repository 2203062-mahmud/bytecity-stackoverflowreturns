"""Answers an ordinary question from documents in force and the bank's live notices."""

from datetime import date, datetime

from sqlalchemy import select

from app.db.models import Document, Notice, Run
from app.engine.clock import city_clock
from app.engine.handlers import Services
from app.engine.llm_cost import with_cost
from app.llm.contract import Language, LLMUnavailableError, QuestionInput, Source, SourceKind
from app.rules.force import LibraryDocument, in_force


async def answer_from_documents(services: Services, run_id, payload: dict, language: str) -> str:
    async with services.sessions() as session:
        run = await session.get_one(Run, run_id)
        rows = list(await session.scalars(select(Document).where(Document.run_id == run_id)))
        notices = list(await session.scalars(select(Notice).where(Notice.bank == payload["bank"])))
    clock = city_clock(run)
    on = (
        (clock.at if clock else run.starts_at).date()
        if (clock or run.starts_at)
        else date(2027, 1, 1)
    )
    library = [
        LibraryDocument(d.id, d.issuer, d.title, d.effective, d.replaces, d.withdrawn_at, d.text)
        for d in rows
        if d.issuer in {payload["bank"], "CITY"}
    ]
    sources = [
        Source(
            id=document.id,
            kind=SourceKind.BANK_DOCUMENT,
            title=document.title,
            text=document.text,
        )
        for document in in_force(library, on)
    ]
    sources.extend(
        Source(id=str(notice.id), kind=SourceKind.NOTICE, title=notice.title, text=notice.body)
        for notice in notices
        if _notice_applies(notice, on)
    )
    asked = QuestionInput(
        text=payload["text"],
        language=Language(language) if language in set(Language) else Language.ENGLISH,
        bank=payload["bank"],
        asked_at=clock.at if clock else run.starts_at or datetime.combine(on, datetime.min.time()),
        sources=sources,
    )
    try:
        answer = (
            await with_cost(
                services,
                services.llm.answer_question(asked),
                run_id=run_id,
                message_id=payload.get("id"),
            )
        ).output
        if answer.found and answer.message:
            return answer.message
    except (LLMUnavailableError, ValueError):
        pass
    return _from_words(payload["text"], language, sources)


def _notice_applies(notice: Notice, on: date) -> bool:
    if notice.starts_on and on < notice.starts_on:
        return False
    if notice.ends_on and on > notice.ends_on:
        return False
    return True


def _from_words(text: str, language: str, sources: list[Source]) -> str:
    words = {word.lower() for word in text.split() if len(word) > 3}
    best = None
    best_score = 0
    for source in sources:
        score = sum(
            1 for word in words if word in source.text.lower() or word in source.title.lower()
        )
        if score > best_score:
            best, best_score = source, score
    if best is None or best_score == 0:
        return {
            "BANGLA": "এই প্রশ্নের উত্তর নথিতে পাইনি। আপনার ব্যাংকে যোগাযোগ করুন।",
            "BANGLISH": "Ei proshner uttor document e pai ni. Apnar bank e jogajog korun.",
            "ENGLISH": "I could not find this in the bank documents. Please contact your bank.",
        }.get(language, "Please contact your bank.")
    snippet = " ".join(best.text.split())[:280]
    if language == "BANGLA":
        return f"{best.title} ({best.id}) অনুযায়ী: {snippet}"
    if language == "BANGLISH":
        return f"{best.title} ({best.id}) onujayi: {snippet}"
    return f"According to {best.title} ({best.id}): {snippet}"
