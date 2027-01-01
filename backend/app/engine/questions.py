"""Answers an ordinary question from documents in force, without a model."""

from datetime import date

from sqlalchemy import select

from app.db.models import Document, Notice, Run
from app.engine.clock import city_clock
from app.engine.handlers import Services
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
    words = {word.lower() for word in payload["text"].split() if len(word) > 3}
    best = None
    best_score = 0
    for document in in_force(library, on):
        score = sum(
            1 for word in words if word in document.text.lower() or word in document.title.lower()
        )
        if score > best_score:
            best, best_score = document, score
    for notice in notices:
        if (notice.starts_on and on < notice.starts_on) or (notice.ends_on and on > notice.ends_on):
            continue
        score = sum(
            1 for word in words if word in notice.title.lower() or word in notice.body.lower()
        )
        if score > best_score:
            best_score = score
            best = LibraryDocument(
                str(notice.id), payload["bank"], notice.title, on, None, None, notice.body
            )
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
