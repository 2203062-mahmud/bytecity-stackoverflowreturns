"""Finds the stolen transfer when a report names none, or names one that doesn't exist."""

from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import select

from app.city.rate_limit import Priority
from app.db.models import Case, CaseMessage, SeenFile
from app.engine.action_log import actions_of, answer_status, is_open
from app.engine.claims import ClockTime, amounts, clock_times, transfer_ids
from app.engine.clock import CITY_TIME
from app.engine.closing import close_case
from app.engine.handlers import Services
from app.engine.lookups import city_run_of, look_up_account, look_up_transfer, look_up_transfers
from app.engine.sending import send_action
from app.engine.theft import continue_case, investigate
from app.llm.contract import AccountRelation

# Who received the money tells equal payments apart, and confirms a theft taken in parts.
QUESTIONS = ("TRANSACTION_ID", "AMOUNT_AND_TIME", "RECIPIENT")
RECENT = timedelta(days=2)
ROUGHLY = 10  # Minutes. Callers round the time.
# A thief who empties an account in parts does it within minutes, and pays accounts that are new
# to the victim. Smaller payments are shopping.
SAME_THEFT = timedelta(minutes=15)
SMALLEST_PART = 1000


@dataclass(frozen=True)
class Claims:
    """What the caller told us about the theft so far."""

    text: str
    transfer_ids: list[str]
    amounts: set[int]
    times: list[ClockTime]
    for_someone_else: bool
    accounts: list[str]
    bank: str
    reported_at: datetime
    recipient: str = ""  # The caller's answer about who received the money


async def transfer_from_message(
    services: Services, run_id, payload: dict, understanding
) -> dict | None:
    attached = [payload["transfer_ref"]] if payload.get("transfer_ref") else []
    written = transfer_ids(" ".join([payload["text"], *understanding.claimed_transfers]))
    claims = Claims(
        text=payload["text"],
        transfer_ids=list(dict.fromkeys([*attached, *written])),
        amounts=amounts(payload["text"]) | set(understanding.claimed_amounts),
        times=clock_times(f"{payload['text']}\n{understanding.claimed_time or ''}"),
        for_someone_else=understanding.about == AccountRelation.SOMEONE_ELSE,
        accounts=payload["customer"]["accounts"],
        bank=payload["bank"],
        reported_at=datetime.fromisoformat(payload["at"]),
    )
    return await _find_transfer(services, run_id, payload["run_id"], claims)


async def identify_theft(services: Services, case: Case, at: datetime, *, closing: bool) -> None:
    """Investigate once we know the transfer. Until then ask, and finally give up."""
    from app.engine.potential_theft import confirmed_parts, flag, potential_theft

    claims = await _claims_of(services, case)
    city_run = await city_run_of(services, case.run_id)
    transfer = await _find_transfer(services, case.run_id, city_run, claims)
    if await _already_handled(services, case, claims, transfer):
        await close_case(services, case, at, outcome="DUPLICATE")
        return
    parts: list[dict] | None = None
    potential = [] if transfer else await potential_theft(services, case, claims)
    confirmed = await confirmed_parts(services, case, potential, claims.recipient)
    if confirmed:
        transfer = await look_up_transfer(services, case.run_id, city_run, confirmed[0]["ref"])
        parts = confirmed[1:]
        for part in parts:  # Keep the bank's own record, as we do for the first transfer.
            await look_up_transfer(services, case.run_id, city_run, part["ref"])
    if transfer is not None:
        await investigate(services, case, transfer, at, parts)
        if closing:
            await continue_case(services, case.id, at, closing=True)
        return
    if potential:
        await flag(services, case, potential[0])
    if closing or not (await _ask_open_questions(services, case) or claims.for_someone_else):
        await close_case(services, case, at, note=await _why_not_found(services, case, potential))


async def _why_not_found(services: Services, case: Case, potential: list[list[dict]]) -> str:
    """Say honestly whether the records disagree, or the caller never told us enough."""
    from app.engine.potential_theft import describe

    if potential:
        return (
            f"{describe(potential[0])} together fit the amount the caller named, but the caller "
            "did not confirm who received the money, so nothing was frozen."
        )
    if await _waiting_for_answers(services, case):
        return "The caller had not answered our questions in time, so the transfer was not found."
    return "The bank's records show no transfer that fits the report."


async def _claims_of(services: Services, case: Case) -> Claims:
    async with services.sessions() as session:
        messages = list(
            await session.scalars(select(CaseMessage).where(CaseMessage.case_id == case.id))
        )
        files = list(await session.scalars(select(SeenFile).where(SeenFile.case_id == case.id)))
    answers = [
        action
        for action in await actions_of(services, case.id, "ASK_CALLER")
        if answer_status(action) == "AVAILABLE" and action.body["info"] in QUESTIONS
    ]
    # Account ids and phone numbers about the receiver are not amounts.
    recipient = [a.result.get("text") or "" for a in answers if a.body["info"] == "RECIPIENT"]
    said = [a.result.get("text") or "" for a in answers if a.body["info"] != "RECIPIENT"]
    readings = [message.understanding or {} for message in messages]
    text = "\n".join([*(message.text for message in messages), *said])
    ids = [message.transfer_ref for message in messages if message.transfer_ref]
    ids += transfer_ids(text)
    claimed_amounts = amounts(text)
    times = clock_times(text)
    for reading in readings:
        times += clock_times(reading.get("claimed_time") or "")
        ids += transfer_ids(" ".join(reading.get("claimed_transfers", [])))
        claimed_amounts |= set(reading.get("claimed_amounts", []))
    for file in files:
        ids += file.transfers
        claimed_amounts |= set(file.amounts)
    return Claims(
        text=text,
        transfer_ids=list(dict.fromkeys(ids)),
        amounts=claimed_amounts,
        times=times,
        for_someone_else=any(
            reading.get("about") == AccountRelation.SOMEONE_ELSE for reading in readings
        ),
        accounts=case.customer_accounts,
        bank=case.caller_bank,
        reported_at=case.opened_at,
        recipient="\n".join(recipient),
    )


async def _find_transfer(services: Services, run_id, city_run: str, claims: Claims) -> dict | None:
    for ref in claims.transfer_ids:
        transfer = await look_up_transfer(services, run_id, city_run, ref)
        if transfer and _could_be_stolen_from(claims, transfer):
            return transfer
    if claims.for_someone_else or not claims.amounts:
        return None
    fitting = [
        row
        for account in claims.accounts
        for row in await look_up_transfers(services, run_id, city_run, account)
        if _fits(row, claims)
    ]
    payment = _the_only_one(fitting, claims.times)
    if payment is None and len(fitting) > 1 and claims.recipient:
        from app.engine.potential_theft import named_by_caller

        named = [
            row
            for row in fitting
            if row.get("other")
            and await named_by_caller(services, run_id, city_run, row["other"], claims.recipient)
        ]
        payment = named[0] if len(named) == 1 else None
    return await look_up_transfer(services, run_id, city_run, payment["ref"]) if payment else None


async def other_parts(services: Services, case: Case, first: dict) -> list[dict]:
    """The other transfers of the same theft, when the money was taken in parts."""
    claims = await _claims_of(services, case)
    city_run = await city_run_of(services, case.run_id)
    payer = first["from_account"]
    if payer not in claims.accounts and claims.accounts:
        return []  # A relative reports it. They may not know about the other transfers.
    rows = await look_up_transfers(services, case.run_id, city_run, payer)
    parts = []
    for row in _could_be_parts(rows, first):
        receiver = await look_up_account(services, case.run_id, city_run, row["other"])
        if receiver.get("type") in {"MERCHANT", "BUSINESS"}:
            continue  # Shopping on the same evening
        if not await covered_elsewhere(services, case, row["ref"]):
            parts.append(row)
    chosen = [row for row in parts if _is_claimed(row, first, parts, claims)]
    for row in chosen:  # Keep the bank's own record, as we did for the first transfer.
        await look_up_transfer(services, case.run_id, city_run, row["ref"])
    return chosen


def _could_be_parts(rows: list[dict], first: dict) -> list[dict]:
    stolen_at = _left_at(first)
    known = {row.get("other") for row in rows if _left_at(row) < stolen_at - SAME_THEFT}
    return [
        row
        for row in rows
        if row["dir"] == "OUT"
        and row["ref"] != first["ref"]
        and row["amount"] >= SMALLEST_PART
        and abs(_left_at(row) - stolen_at) <= SAME_THEFT
        and row.get("other") not in {None, "CASH", *known}
    ]


def _is_claimed(row: dict, first: dict, parts: list[dict], claims: Claims) -> bool:
    """A caller who names an amount tells us whether there was more than the first transfer."""
    total = first["amount"] + sum(part["amount"] for part in parts)
    if row["ref"] in claims.transfer_ids or {row["amount"], total} & claims.amounts:
        return True
    return first["amount"] not in claims.amounts


def _the_only_one(payments: list[dict], times: list[ClockTime]) -> dict | None:
    """The claimed time can tell equal payments apart. When it doesn't, we don't guess."""
    if len(payments) == 1:
        return payments[0]
    for tolerance in (0, ROUGHLY):
        close = [
            p for p in payments if any(t.minutes_from(_left_at(p)) <= tolerance for t in times)
        ]
        if close:
            return close[0] if len(close) == 1 else None
    return None


def _left_at(row: dict) -> datetime:
    return datetime.fromisoformat(row["at"]).astimezone(CITY_TIME)


def _could_be_stolen_from(claims: Claims, transfer: dict) -> bool:
    """A caller can't report any transfer in the city as stolen from them."""
    if claims.for_someone_else:
        return True
    if claims.accounts:
        return transfer["from_account"] in claims.accounts
    # A bank that isn't connected doesn't tell us which accounts are the caller's.
    return transfer["from_bank"] == claims.bank


def _fits(row: dict, claims: Claims) -> bool:
    return (
        row["dir"] == "OUT"
        and row.get("other") not in {"CASH", *claims.accounts}
        and row["amount"] in claims.amounts
        and claims.reported_at - RECENT <= _left_at(row) <= claims.reported_at
    )


async def _already_handled(
    services: Services, case: Case, claims: Claims, transfer: dict | None
) -> bool:
    """Does another case cover this theft? A relative may know only a name and an amount."""
    if transfer is not None:
        return await covered_elsewhere(services, case, transfer["ref"])
    others = await _other_thefts(services, case)
    text = claims.text.casefold()
    return any(
        other.amount_stolen in claims.amounts
        and (other.customer_id == case.customer_id or other.customer_name.casefold() in text)
        for other in others
    )


async def covered_elsewhere(services: Services, case: Case, transfer_ref: str) -> bool:
    """Two cases for one theft would freeze the same money twice."""
    others = await _other_thefts(services, case)
    return any(transfer_ref in [other.transfer_ref, *other.more_transfers] for other in others)


async def _other_thefts(services: Services, case: Case) -> list[Case]:
    async with services.sessions() as session:
        return list(
            await session.scalars(
                select(Case).where(
                    Case.run_id == case.run_id,
                    Case.id != case.id,
                    Case.kind == "THEFT",
                    Case.amount_stolen > 0,
                )
            )
        )


async def _ask_open_questions(services: Services, case: Case) -> bool:
    """Ask everything at once, because the money keeps moving. True while an answer may come."""
    waiting = False
    for info in QUESTIONS:
        questions = await actions_of(services, case.id, "ASK_CALLER", info=info)
        if not questions:
            request = {"type": "ASK_CALLER", "info": info}
            await send_action(services, case, request, Priority.NORMAL)
            waiting = True
        elif _may_still_answer(questions):
            waiting = True
    return waiting


async def _waiting_for_answers(services: Services, case: Case) -> bool:
    for info in QUESTIONS:
        if _may_still_answer(await actions_of(services, case.id, "ASK_CALLER", info=info)):
            return True
    return False


def _may_still_answer(questions: list) -> bool:
    return any(is_open(q) or answer_status(q) == "LATER" for q in questions)
