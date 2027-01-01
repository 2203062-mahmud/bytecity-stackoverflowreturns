"""Loads a run's documents and turns them into rules."""

import logging
import uuid
from datetime import date, datetime

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert

from app.db.models import ChannelRuleRow, Document, RulePolicyRow
from app.engine.handlers import Services
from app.llm import create_llm_service
from app.llm.contract import DocumentInput, LLMUnavailableError
from app.rules.extract import extract_rules
from app.rules.force import LibraryDocument, in_force
from app.rules.text import pdf_text

logger = logging.getLogger(__name__)


async def load_run_documents(services: Services, run_id: uuid.UUID, city_run_id: str) -> None:
    documents = await services.city.run_documents(city_run_id)
    llm = create_llm_service()
    library: list[LibraryDocument] = []
    compiled_by_id = {}
    async with services.sessions.begin() as session:
        for raw in documents:
            text = raw.get("body") or ""
            if not text and raw.get("attachment"):
                text = pdf_text(await services.city.document_file(raw["id"]))
            withdrawn = raw.get("withdrawn_at")
            values = {
                "issuer": raw["issuer"],
                "title": raw["title"],
                "issued": date.fromisoformat(raw["issued"]),
                "effective": date.fromisoformat(raw["effective"]),
                "replaces": raw.get("replaces"),
                "withdrawn_at": datetime.fromisoformat(withdrawn) if withdrawn else None,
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
                    None,
                    text,
                )
            )
            compiled_by_id[raw["id"]] = await _compile(llm, raw, text)

        await session.execute(delete(RulePolicyRow).where(RulePolicyRow.run_id == run_id))
        await session.execute(delete(ChannelRuleRow).where(ChannelRuleRow.run_id == run_id))
        replaced: dict[str, set[str]] = {}
        for document_id, compiled in compiled_by_id.items():
            row = await session.get(Document, (run_id, document_id))
            if row:
                row.compiled = compiled.model_dump(mode="json")
            if compiled.replaces_sections:
                replaced[document_id] = set(compiled.replaces_sections)

        on = date(2027, 1, 1)
        active = {d.id for d in in_force(library, on, replaced)}
        for document_id, compiled in compiled_by_id.items():
            if document_id not in active:
                continue
            source = next(d for d in library if d.id == document_id)
            issuer = source.issuer
            if issuer not in {"BCB", "DOEL", "NEON", "OHB", "SKY"}:
                continue
            if not _about_fraud(source.title, source.text):
                continue
            skip_freeze = any(
                item.startswith(document_id) for item in replaced_sections_of(compiled_by_id)
            ) or bool(compiled.channel_rules)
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


def _about_fraud(title: str, text: str) -> bool:
    blob = f"{title}\n{text[:400]}".lower()
    return any(word in blob for word in ("fraud", "freeze", "ফ্রিজ", "জালিয়াতি", "ফ্রড", "protection"))


def replaced_sections_of(compiled_by_id: dict) -> set[str]:
    found: set[str] = set()
    for compiled in compiled_by_id.values():
        found.update(compiled.replaces_sections)
    return found


async def _compile(llm, raw: dict, text: str):
    document = DocumentInput(
        id=raw["id"],
        issuer=raw["issuer"],
        title=raw["title"],
        effective=date.fromisoformat(raw["effective"]),
        replaces=raw.get("replaces"),
        text=text,
    )
    try:
        result = await llm.compile_document(document)
        if result.output.policies or result.output.channel_rules:
            return result.output
    except LLMUnavailableError:
        pass
    return extract_rules(document)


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
