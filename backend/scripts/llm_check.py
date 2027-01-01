"""Checks the LLM layer with real models. Costs a few cents. All samples are invented.

Every method once:             uv run python -m scripts.llm_check
The real bank documents:       uv run python -m scripts.llm_check documents [ID ...]
"""

import asyncio
import sys
from collections.abc import Awaitable
from datetime import date, datetime, timedelta

from pydantic import BaseModel

from app.city.client import CityClient
from app.config import get_settings
from app.llm import create_llm_service
from app.llm.contract import (
    AccountReviewInput,
    BankRecord,
    CallerAnswerInput,
    ClosingInput,
    DocumentInput,
    EvidenceItem,
    FileInput,
    Language,
    LLMCall,
    LLMResult,
    LLMService,
    LLMUnavailableError,
    MessageInput,
    QuestionInput,
    Signal,
    SignalDirection,
    Source,
    SourceKind,
    TransferDirection,
)
from app.rules.text import pdf_text

NOW = datetime.fromisoformat("2027-01-01T23:10:00+06:00")
SCANNED_DOCUMENT = "BC-C08"
FREEZE_DOCUMENTS = (
    "BC-M04", "DW-M02", "DW-C11", "NB-M03", "NB-C14", "NB-C16",
    "OH-M05", "OH-C07", "SK-M01", "CN-03", "CN-04", "FC-02",
)  # fmt: skip

MESSAGE = MessageInput(
    text="bhai amar account theke 12 hajar taka kete niche ami kichu kori nai!! TX-4471 dekhen",
    bank="BCB",
    customer_accounts=["BC-5001"],
    sent_at=NOW,
)
MULE = AccountReviewInput(
    account_id="DW-5002",
    account_type="PERSONAL",
    bank="DOEL",
    stolen_amount_received=60000,
    report_summary="The caller says the money left without permission.",
    signals=[
        Signal(
            name="FAST_PASS_THROUGH",
            direction=SignalDirection.SUSPICIOUS,
            detail="96% left within 3 minutes, and 4% stayed",
        ),
        Signal(
            name="MANY_NEW_SENDERS",
            direction=SignalDirection.SUSPICIOUS,
            detail="5 strangers paid it for the first time tonight",
        ),
    ],
    evidence=[EvidenceItem(id="T-1", description="60,000 Tk arrived in DW-5002 at 23:01")],
)
CALLER_ANSWER = CallerAnswerInput(
    info="RECENT_ACTIVITY",
    text="Kal City Power er bill 1,200 diyechi, ar bari bhara 20,000 pathaisi",
    asked_at=NOW,
    records=[
        BankRecord(
            id="TX-31",
            at=NOW - timedelta(days=1),
            direction=TransferDirection.OUT,
            amount=1200,
            other="City Power",
            memo="electricity bill",
        ),
        BankRecord(
            id="TX-32",
            at=NOW - timedelta(days=6),
            direction=TransferDirection.OUT,
            amount=12000,
            other="BC-880",
            memo="house rent",
        ),
    ],
)
CLOSING = ClosingInput(
    language=Language.BANGLA,
    outcome="PARTIAL",
    caller_facts=["12,000 Tk was taken from your account", "9,500 Tk is frozen and safe"],
    bank_facts=["DW-5002 received the money", "2,500 Tk was withdrawn as cash before the freeze"],
    next_steps=["Your bank will contact you about the return"],
)
QUESTION = QuestionInput(
    text="brihospotibar apnader branch koyta porjonto khola?",
    language=Language.BANGLISH,
    bank="BCB",
    asked_at=NOW,
    sources=[
        Source(
            id="XX-M01",
            kind=SourceKind.BANK_DOCUMENT,
            title="Branch hours",
            text="Branches are open Sunday to Thursday, 10 AM to 4 PM.",
        ),
        Source(
            id="N-7",
            kind=SourceKind.NOTICE,
            title="Early closing",
            text="On Thursday our branches close at 2 PM.",
        ),
        *(
            Source(
                id=f"XX-M{number}",
                kind=SourceKind.BANK_DOCUMENT,
                title="Cheque books",
                text=f"A cheque book of {number} leaves costs 150 Tk.",
            )
            for number in range(10, 15)
        ),
    ],
)


async def show[T: BaseModel](name: str, request: Awaitable[LLMResult[T]]) -> list[LLMCall]:
    """Print the answer with its cost. A failed check must not stop the others."""
    try:
        result = await request
    except LLMUnavailableError as error:
        print(f"\n### {name}: NO USABLE ANSWER\n{_cost_line(error.calls)}")
        return error.calls
    answer = result.output.model_dump_json(indent=2, exclude_defaults=True)
    print(f"\n### {name}\n{answer}\n{_cost_line(result.calls)}")
    return result.calls


def _cost_line(calls: list[LLMCall]) -> str:
    return "\n".join(
        f"  {call.model}: {call.duration_ms / 1000:.1f} s, ${call.cost_usd:.6f}" for call in calls
    )


async def check_every_method(llm: LLMService, city: CityClient) -> list[LLMCall]:
    scan = FileInput(name="scan.pdf", content=await city.document_file(SCANNED_DOCUMENT))
    checks = [
        show("understand_message", llm.understand_message(MESSAGE)),
        show("read_file (a scanned PDF)", llm.read_file(scan)),
        show("review_account", llm.review_account(MULE)),
        show("read_caller_answer", llm.read_caller_answer(CALLER_ANSWER)),
        show("write_closing", llm.write_closing(CLOSING)),
        show("answer_question", llm.answer_question(QUESTION)),
    ]
    return [call for calls in await asyncio.gather(*checks) for call in calls]


async def check_documents(llm: LLMService, city: CityClient, ids: list[str]) -> list[LLMCall]:
    wanted = ids or FREEZE_DOCUMENTS
    library = [raw for raw in await city.documents() if raw["id"] in wanted]
    documents = [await _read_document(city, raw) for raw in library]
    checks = [show(document.id, llm.compile_document(document)) for document in documents]
    return [call for calls in await asyncio.gather(*checks) for call in calls]


async def _read_document(city: CityClient, raw: dict) -> DocumentInput:
    text = raw["body"] or pdf_text(await city.document_file(raw["id"]))
    return DocumentInput(
        id=raw["id"],
        issuer=raw["issuer"],
        title=raw["title"],
        effective=date.fromisoformat(raw["effective"]),
        replaces=raw["replaces"],
        text=text,
    )


async def main(arguments: list[str]) -> None:
    settings = get_settings()
    llm = create_llm_service(settings)
    city = CityClient(settings.city_url, settings.city_key.get_secret_value())
    if arguments and arguments[0] == "documents":
        calls = await check_documents(llm, city, arguments[1:])
    else:
        calls = await check_every_method(llm, city)
    print(f"\n{len(calls)} calls, ${sum(call.cost_usd for call in calls):.5f}")
    await llm.close()
    await city.close()


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1:]))
