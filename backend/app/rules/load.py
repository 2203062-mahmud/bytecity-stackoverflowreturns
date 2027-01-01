"""Loads a run's documents and turns them into rules."""

import asyncio
import logging
import uuid
from datetime import UTC, date, datetime

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import ChannelRuleRow, Document, RulePolicyRow, Run
from app.engine.clock import city_clock
from app.engine.handlers import Services
from app.llm.checks import mentions
from app.llm.contract import CompiledDocument, DocumentInput, LLMService, LLMUnavailableError
from app.rules.extract import extract_rules
from app.rules.force import BANKS, LibraryDocument, in_force
from app.rules.text import pdf_text

logger = logging.getLogger(__name__)

# Used only when a run has no clock yet.
FIRST_NIGHT = date(2027, 1, 1)


async def load_run_documents(services: Services, run_id: uuid.UUID, city_run_id: str) -> None:
    documents = await services.city.run_documents(city_run_id)
    library: list[LibraryDocument] = []
    compiled_before: dict[str, CompiledDocument] = {}
    async with services.sessions.begin() as session:
        today = _city_date(await session.get_one(Run, run_id))
        for raw in documents:
            known = await _read_before(session, raw)
            text = raw.get("body") or ""
            if not text and raw.get("attachment"):
                text = known.text if known else ""
                text = text or pdf_text(await services.city.document_file(raw["id"]))
            if known and known.compiled and known.text == text:
                compiled_before[raw["id"]] = CompiledDocument.model_validate(known.compiled)
            withdrawn = raw.get("withdrawn_at")
            withdrawn_at = datetime.fromisoformat(withdrawn) if withdrawn else None
            values = {
                "issuer": raw["issuer"],
                "title": raw["title"],
                "issued": date.fromisoformat(raw["issued"]),
                "effective": date.fromisoformat(raw["effective"]),
                "replaces": raw.get("replaces"),
                "withdrawn_at": withdrawn_at,
                "format": "PDF" if raw.get("attachment") else "TEXT",
                "text": text,
            }
            await session.execute(
                insert(Document)
                .values(run_id=run_id, id=raw["id"], **values)
                .on_conflict_do_update(index_elements=["run_id", "id"], set_=values)
            )
            library.append(
                LibraryDocument(
                    raw["id"],
                    raw["issuer"],
                    raw["title"],
                    date.fromisoformat(raw["effective"]),
                    raw.get("replaces"),
                    withdrawn_at,
                    text,
                )
            )
        unread = [document for document in library if document.id not in compiled_before]
        compiled_now = await _compile_all(services.llm, unread)
        provisional = {id for id, (_, final) in compiled_now.items() if not final}
        compiled_by_id = compiled_before | {id: rules for id, (rules, _) in compiled_now.items()}

        await session.execute(delete(RulePolicyRow).where(RulePolicyRow.run_id == run_id))
        await session.execute(delete(ChannelRuleRow).where(ChannelRuleRow.run_id == run_id))
        replaced: dict[str, set[str]] = {}
        for document_id, compiled in compiled_by_id.items():
            row = await session.get(Document, (run_id, document_id))
            if row:
                row.compiled = compiled.model_dump(mode="json")
                row.compiled_by_model = document_id not in provisional
            if compiled.replaces_sections:
                replaced[document_id] = set(compiled.replaces_sections)

        active = {d.id for d in in_force(library, today, replaced)}
        # A document that is fake, withdrawn or not yet in force replaces nothing.
        replaced_now = {item for id, items in replaced.items() if id in active for item in items}
        for document_id, compiled in compiled_by_id.items():
            if document_id not in active:
                continue
            source = next(d for d in library if d.id == document_id)
            issuer = source.issuer
            if not _may_hold_rules(source):
                continue
            skip_freeze = any(mentions(item, document_id) for item in replaced_now) or bool(
                compiled.channel_rules
            )
            for policy in compiled.policies:
                if skip_freeze and policy.action == "FREEZE":
                    continue
                session.add(
                    RulePolicyRow(
                        run_id=run_id,
                        document_id=document_id,
                        bank=issuer,
                        action=policy.action,
                        section=policy.section,
                        basis=policy.basis,
                        required_evidence=list(policy.required_evidence),
                        amount_above=policy.amount_above,
                        amount_up_to=policy.amount_up_to,
                        max_per_request=policy.max_per_request,
                        may_split=policy.may_split,
                        one_request_per_case=policy.one_request_per_case,
                        kind=policy.kind,
                        duration_minutes=policy.duration_minutes,
                        renewable=policy.renewable,
                    )
                )
            for rule in compiled.channel_rules:
                session.add(
                    ChannelRuleRow(
                        run_id=run_id,
                        document_id=document_id,
                        bank=issuer,
                        channel=rule.channel,
                        from_time=rule.from_time,
                        until_time=rule.until_time,
                        section=rule.section,
                    )
                )
    logger.info("Run %s: loaded %d documents", city_run_id, len(documents))


async def _read_before(session: AsyncSession, raw: dict) -> Document | None:
    """The same document from this or an earlier run, if a model has read it. Reading costs money
    and time. What code read while the models were down is read again.
    """
    return await session.scalar(
        select(Document)
        .join(Run, Run.id == Document.run_id)
        .where(
            Document.id == raw["id"],
            Document.title == raw["title"],
            Document.issuer == raw["issuer"],
            Document.issued == date.fromisoformat(raw["issued"]),
            Document.effective == date.fromisoformat(raw["effective"]),
            Document.replaces.is_not_distinct_from(raw.get("replaces")),
            Document.compiled_by_model.is_(True),
        )
        .order_by(Run.created_real.desc())
        .limit(1)
    )


def _city_date(run: Run) -> date:
    """Read after midnight, a document can have come into force since the run began."""
    clock = city_clock(run)
    return clock.now(datetime.now(UTC)).date() if clock else FIRST_NIGHT


def _may_hold_rules(document: LibraryDocument) -> bool:
    return document.issuer in BANKS and _about_fraud(document.title, document.text)


def _about_fraud(title: str, text: str) -> bool:
    blob = f"{title}\n{text[:400]}".lower()
    return any(word in blob for word in ("fraud", "freeze", "ফ্রিজ", "জালিয়াতি", "ফ্রড", "protection"))


async def _compile_all(
    llm: LLMService, library: list[LibraryDocument]
) -> dict[str, tuple[CompiledDocument, bool]]:
    """All at the same time, because the run's clock is already ticking."""
    compiled = await asyncio.gather(*(_compile(llm, document) for document in library))
    return {rules.document_id: (rules, final) for rules, final in compiled}


async def _compile(llm: LLMService, source: LibraryDocument) -> tuple[CompiledDocument, bool]:
    """The rules, and whether they are final. What code read instead of a model is not."""
    document = DocumentInput(
        id=source.id,
        issuer=source.issuer,
        title=source.title,
        effective=source.effective,
        replaces=source.replaces,
        text=source.text,
    )
    if not _may_hold_rules(source):
        return extract_rules(document), bool(source.text)
    try:
        result = await llm.compile_document(document)
    except LLMUnavailableError:
        return extract_rules(document), False
    # Without calls no model has read it. With calls, finding no rule is an answer too.
    return (result.output, True) if result.calls else (extract_rules(document), False)


async def policies_for(services: Services, run_id: uuid.UUID, bank: str) -> list[RulePolicyRow]:
    async with services.sessions() as session:
        return list(
            await session.scalars(
                select(RulePolicyRow).where(
                    RulePolicyRow.run_id == run_id, RulePolicyRow.bank == bank
                )
            )
        )


async def channels_for(services: Services, run_id: uuid.UUID, bank: str) -> list[ChannelRuleRow]:
    async with services.sessions() as session:
        return list(
            await session.scalars(
                select(ChannelRuleRow).where(
                    ChannelRuleRow.run_id == run_id, ChannelRuleRow.bank == bank
                )
            )
        )
