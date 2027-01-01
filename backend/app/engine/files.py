"""Downloads a caller PDF, reads it, and checks it against the bank records."""

import logging
import re
import uuid

from app.db.models import Case, SeenFile, SeenTransfer
from app.engine.handlers import Services
from app.engine.llm_cost import with_cost
from app.llm.contract import FileInput, FileReading, LLMUnavailableError
from app.llm.fallback import FallbackLLMService
from app.rules.text import pdf_text

logger = logging.getLogger(__name__)
TRANSFER = re.compile(r"\bTX-\d+\b")
AMOUNT = re.compile(r"\b(\d{1,3}(?:,\d{3})+|\d{4,})\b")


async def read_attachments(
    services: Services,
    run_id: uuid.UUID,
    city_run_id: str,
    case_id: uuid.UUID | None,
    attachments: list[dict],
) -> list[SeenFile]:
    saved = []
    for attachment in attachments:
        saved.append(await read_one(services, run_id, city_run_id, case_id, attachment))
    return saved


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
    name = attachment.get("name") or file_id
    payload = FileInput(name=name, content=content, extracted_text=extracted)
    reading = await _read(services, run_id, case_id, payload)
    extra_transfers, extra_amounts = facts_from_text(reading.text or extracted or "")
    transfers = list(dict.fromkeys([*reading.transfers, *extra_transfers]))
    amounts = list(dict.fromkeys([*reading.amounts, *extra_amounts]))
    matches = await _matches_records(services, run_id, case_id, transfers, amounts)
    row = SeenFile(
        run_id=run_id,
        id=file_id,
        case_id=case_id,
        name=name,
        text=reading.text,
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


async def _read(
    services: Services, run_id: uuid.UUID, case_id: uuid.UUID | None, payload: FileInput
) -> FileReading:
    try:
        answer = services.llm.read_file(payload)
        return (await with_cost(services, answer, run_id=run_id, case_id=case_id)).output
    except LLMUnavailableError:
        return (await FallbackLLMService().read_file(payload)).output


async def _matches_records(
    services: Services,
    run_id: uuid.UUID,
    case_id: uuid.UUID | None,
    transfers: list[str],
    amounts: list[int],
) -> bool:
    if case_id is None:
        return False
    async with services.sessions() as session:
        case = await session.get(Case, case_id)
        if case is None or not case.transfer_ref:
            return False
        transfer = await session.get(SeenTransfer, (run_id, case.transfer_ref))
    if transfer is None or (not transfers and not amounts):
        return False
    transfer_ok = not transfers or case.transfer_ref in transfers
    amount_ok = not amounts or transfer.amount in amounts
    return transfer_ok and amount_ok


def facts_from_text(text: str) -> tuple[list[str], list[int]]:
    transfers = TRANSFER.findall(text)
    amounts = [int(value.replace(",", "")) for value in AMOUNT.findall(text)]
    return transfers, amounts
