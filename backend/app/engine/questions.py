"""Answers an ordinary question from what the bank tells its customers."""

import re
import uuid
from datetime import UTC, date, datetime

from sqlalchemy import select

from app.db.models import Document, Notice, Run
from app.engine.clock import CITY_TIME, city_clock
from app.engine.handlers import Services
from app.llm.contract import Language, LLMUnavailableError, QuestionInput, Source, SourceKind
from app.rules.force import LibraryDocument, in_force

NOT_FOUND = {
    Language.BANGLA: "এই প্রশ্নের উত্তর নথিতে পাইনি। আপনার ব্যাংকে যোগাযোগ করুন।",
    Language.BANGLISH: "Ei proshner uttor document e pai ni. Apnar bank e jogajog korun.",
    Language.ENGLISH: "I could not find this in the bank documents. Please contact your bank.",
}
ACCORDING_TO = {
    Language.BANGLA: "{title} অনুযায়ী: {text}",
    Language.BANGLISH: "{title} onujayi: {text}",
    Language.ENGLISH: "According to {title}: {text}",
}
# Telling customers how a bank finds thieves would help the thieves.
FOR_STAFF = re.compile(
    r"team guide|partner guide|fraud desk|fraud manual|customer protection (team|manual)"
    r"|for (the )?\S+ team|to all branch staff|to branch managers|freeze|ফ্রিজ",
    re.IGNORECASE,
)
HEADING_SIZE = 500  # Who a document is for is said at its start.
ANSWER_SIZE = 280
MAX_SOURCES = 12
SOURCE_SIZE = 6000


async def answer_from_documents(
    services: Services, run_id: uuid.UUID, payload: dict, language: str
) -> str:
    sources = await public_sources(services, run_id, payload["bank"])
    ranked = _most_relevant(payload["text"], sources)
    question = QuestionInput(
        text=payload["text"],
        language=Language(language),
        bank=payload["bank"],
        asked_at=datetime.fromisoformat(payload["at"]),
        # A question in Bangla may share no word with an English document, so keep others too.
        sources=[*ranked, *(s for s in sources if s not in ranked)][:MAX_SOURCES],
    )
    try:
        result = await services.llm.answer_question(question)
        if result.calls:
            return result.output.message
    except LLMUnavailableError:
        pass
    return _best_passage(question, ranked)


async def public_sources(services: Services, run_id: uuid.UUID, bank: str) -> list[Source]:
    """Today's notices first, then the bank's and the city's documents that customers may read."""
    async with services.sessions() as session:
        run = await session.get_one(Run, run_id)
        rows = list(
            await session.scalars(
                select(Document).where(
                    Document.run_id == run_id, Document.issuer.in_([bank, "CITY"])
                )
            )
        )
        notices = list(await session.scalars(select(Notice).where(Notice.bank == bank)))
    today = _city_today(run)
    library = [
        LibraryDocument(d.id, d.issuer, d.title, d.effective, d.replaces, d.withdrawn_at, d.text)
        for d in rows
    ]
    found = [
        Source(id=str(n.id), kind=SourceKind.NOTICE, title=n.title, text=n.body)
        for n in notices
        if (n.starts_on or today) <= today <= (n.ends_on or today)
    ]
    for document in in_force(library, today):
        if document.text and not FOR_STAFF.search(document.title + document.text[:HEADING_SIZE]):
            text = document.text[:SOURCE_SIZE]
            kind = SourceKind.BANK_DOCUMENT
            found.append(Source(id=document.id, kind=kind, title=document.title, text=text))
    return found


def _city_today(run: Run) -> date:
    clock = city_clock(run)
    now = clock.now(datetime.now(UTC)) if clock else run.starts_at or datetime.now(UTC)
    return now.astimezone(CITY_TIME).date()


def _most_relevant(question: str, sources: list[Source]) -> list[Source]:
    """Sources that share words with the question. Of equals, a notice comes first."""
    words = _words(question)
    scores = {s.id: len(words & _words(f"{s.title} {s.text}")) for s in sources}
    return sorted((s for s in sources if scores[s.id]), key=lambda s: -scores[s.id])


def _words(text: str) -> set[str]:
    """Singular and plural count as the same word."""
    return {word.rstrip("s") for word in re.findall(r"\w{4,}", text.lower())}


def _best_passage(question: QuestionInput, ranked: list[Source]) -> str:
    """Without a model: the paragraph that shares the most words with the question."""
    words = _words(question.text)
    best, best_text, best_score = None, "", 1
    for source in ranked:
        for paragraph in re.split(r"\n\s*\n", source.text):
            score = len(words & _words(paragraph))
            if score > best_score or (score == 1 and source.kind is SourceKind.NOTICE and not best):
                best, best_text, best_score = source, paragraph, score
    if best is None:
        return NOT_FOUND[question.language]
    text = " ".join(re.sub(r"[#*|]", " ", best_text).split())[:ANSWER_SIZE]
    return ACCORDING_TO[question.language].format(title=best.title, text=text)
