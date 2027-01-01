"""Downloads a caller PDF, reads it, and checks it against the bank records."""

import logging
import re
import uuid

from sqlalchemy import select

from app.db.models import Case, SeenFile, SeenTransfer
from app.engine.handlers import Services
from app.engine.model_costs import working_on
from app.llm.contract import FileInput, FileKind, LLMUnavailableError
from app.llm.fallback import FallbackLLMService
from app.rules.text import pdf_text, without_nul

logger = logging.getLogger(__name__)
TRANSFER = re.compile(r"\bTX-\d+\b")
POLICE_REPORT = re.compile(r"police|\bGD\b|general diary|থানা|জিডি|পুলিশ", re.IGNORECASE)
AMOUNT = re.compile(r"\b(\d{1,3}(?:,\d{3})+|\d{4,})\b")


async def read_attachments(
    services: Services,
    run_id: uuid.UUID,
    city_run_id: str,
    case_id: uuid.UUID | None,
    attachments: list[dict],
) -> list[SeenFile]:
    with working_on(case_id=case_id):
        return [
            await read_one(services, run_id, city_run_id, case_id, attachment)
            for attachment in attachments
        ]


async def adopt_police_report(services: Services, case_id: uuid.UUID) -> None:
    """Use a police report as evidence, whenever it came, if it describes this very theft."""
    async with services.sessions.begin() as session:
        case = await session.get_one(Case, case_id)
        if case.police_report_id or not case.transfer_ref:
            return
        files = list(await session.scalars(select(SeenFile).where(SeenFile.case_id == case_id)))
        for file in files:
            if not _is_police_report(file):
                continue
            if await _matches_records(services, case, file.transfers, file.amounts):
                file.matches_records = True
                case.police_report_id = file.id
                return
            logger.warning("Police report %s does not match the case records", file.id)


def _is_police_report(file: SeenFile) -> bool:
    return file.kind == FileKind.POLICE_REPORT or bool(POLICE_REPORT.search(file.text))


async def read_one(
    services: Services,
    run_id: uuid.UUID,
    city_run_id: str,
    case_id: uuid.UUID | None,
    attachment: dict,
) -> SeenFile:
    file_id = attachment["id"]
    async with services.sessions() as session:
        existing = await session.get(SeenFile, (run_id, file_id))
        if existing:
            return existing
    content = await services.city.file(city_run_id, file_id)
    extracted = pdf_text(content) or None
    reading = await _read(services, attachment.get("name") or file_id, content, extracted)
    extra_transfers, extra_amounts = facts_from_text(reading.text or extracted or "")
    transfers = list(dict.fromkeys([*reading.transfers, *extra_transfers]))
    amounts = list(dict.fromkeys([*reading.amounts, *extra_amounts]))
    async with services.sessions() as session:
        case = await session.get(Case, case_id) if case_id else None
    matches = bool(case) and await _matches_records(services, case, transfers, amounts)
    row = SeenFile(
        run_id=run_id,
        id=file_id,
        case_id=case_id,
        name=attachment.get("name") or file_id,
        text=without_nul(reading.text),
        kind=reading.kind,
        amounts=amounts,
        transfers=transfers,
        accounts=reading.accounts,
        matches_records=matches,
    )
    async with services.sessions.begin() as session:
        await session.merge(row)
    logger.info("Read file %s as %s", file_id, reading.kind)
    return row


async def _read(services: Services, name: str, content: bytes, extracted: str | None):
    payload = FileInput(name=name, content=content, extracted_text=extracted)
    try:
        return (await services.llm.read_file(payload)).output
    except LLMUnavailableError:
        return (await FallbackLLMService().read_file(payload)).output


async def _matches_records(
    services: Services, case: Case, transfers: list[str], amounts: list[int]
) -> bool:
    refs = [ref for ref in [case.transfer_ref, *case.more_transfers] if ref]
    async with services.sessions() as session:
        found = [await session.get(SeenTransfer, (case.run_id, ref)) for ref in refs]
    stolen = [transfer.amount for transfer in found if transfer]
    if not stolen or not (transfers or amounts):
        return False
    transfer_ok = not transfers or bool(set(refs) & set(transfers))
    amount_ok = not amounts or bool({*stolen, sum(stolen)} & set(amounts))
    return transfer_ok and amount_ok


def facts_from_text(text: str) -> tuple[list[str], list[int]]:
    transfers = TRANSFER.findall(text)
    amounts = [int(value.replace(",", "")) for value in AMOUNT.findall(text)]
    return transfers, amounts
