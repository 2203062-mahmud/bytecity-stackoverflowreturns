"""Finds the stolen transfer when a report names none, or names one that doesn't exist."""

import re
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import select

from app.city.rate_limit import Priority
from app.db.models import Case, CaseMessage, SeenFile
from app.engine.action_log import actions_of, answer_status, is_open
from app.engine.claims import ClockTime, amounts, clock_times, transfer_ids
from app.engine.clock import CITY_TIME
from app.engine.handlers import Services
from app.engine.theft import (
    _account_transfers,
    _city_run,
    _close,
    _investigate,
    _send_action,
    _transfer,
    continue_case,
)
from app.llm.contract import AccountRelation

QUESTIONS = ("TRANSACTION_ID", "AMOUNT_AND_TIME")
RECENT = timedelta(days=2)
ROUGHLY = 10  # Minutes. Callers round the time.
NEARBY = timedelta(hours=2)
MORE_THAN_ONCE = re.compile(
    r"\b(twice|two times|duibar|dui bar|দুইবার|both payments|two payments)\b",
    re.IGNORECASE,
)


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
    claims = await _claims_of(services, case)
    city_run = await _city_run(services, case.run_id)
    transfer = await _find_transfer(services, case.run_id, city_run, claims)
    if await _already_handled(services, case, claims, transfer):
        await _close(services, case, [], [], at, outcome="DUPLICATE")
        return
    if transfer is not None:
        await _investigate(services, case, transfer, at)
        if closing:
            await continue_case(services, case.id, at, closing=True)
        return
    if closing or not (await _ask_open_questions(services, case) or claims.for_someone_else):
        note = "The bank's records show no transfer that fits the report."
        await _close(services, case, [], [], at, note=note)


async def _claims_of(services: Services, case: Case) -> Claims:
    async with services.sessions() as session:
        messages = list(
            await session.scalars(select(CaseMessage).where(CaseMessage.case_id == case.id))
        )
        files = list(await session.scalars(select(SeenFile).where(SeenFile.case_id == case.id)))
    answers = [
        action.result.get("text") or ""
        for action in await actions_of(services, case.id, "ASK_CALLER")
        if answer_status(action) == "AVAILABLE" and action.body["info"] in QUESTIONS
    ]
    readings = [message.understanding or {} for message in messages]
    text = "\n".join([*(message.text for message in messages), *answers])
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
    )


async def _find_transfer(services: Services, run_id, city_run: str, claims: Claims) -> dict | None:
    for ref in claims.transfer_ids:
        transfer = await _transfer(services, run_id, city_run, ref)
        if transfer and _could_be_stolen_from(claims, transfer):
            return transfer
    if claims.for_someone_else or not claims.amounts:
        return None
    fitting = [
        row
        for account in claims.accounts
        for row in await _account_transfers(services, run_id, city_run, account)
        if _fits(row, claims)
    ]
    payment = _the_only_one(fitting, claims.times)
    return await _transfer(services, run_id, city_run, payment["ref"]) if payment else None


async def stolen_transfers(
    services: Services, run_id, city_run: str, claims: Claims, primary: dict | None
) -> list[dict]:
    """Every stolen transfer this report covers, not only the one named first."""
    found: list[dict] = []
    seen: set[str] = set()
    for ref in claims.transfer_ids:
        transfer = await _transfer(services, run_id, city_run, ref)
        if transfer and _could_be_stolen_from(claims, transfer) and transfer["ref"] not in seen:
            found.append(transfer)
            seen.add(transfer["ref"])
    if primary and primary["ref"] not in seen and _could_be_stolen_from(claims, primary):
        found.append(primary)
        seen.add(primary["ref"])
    if not found:
        return []
    found_total = sum(transfer["amount"] for transfer in found)
    claimed = max(claims.amounts) if claims.amounts else 0
    wants_more = bool(MORE_THAN_ONCE.search(claims.text)) or claimed > found_total
    if not wants_more or not claims.accounts:
        return found
    window_start = min(datetime.fromisoformat(t["at"]) for t in found) - NEARBY
    window_end = max(datetime.fromisoformat(t["at"]) for t in found) + NEARBY
    extras: list[dict] = []
    for account in claims.accounts:
        for row in await _account_transfers(services, run_id, city_run, account):
            if row["dir"] != "OUT" or row["ref"] in seen:
                continue
            if row.get("other") in {*claims.accounts, "CASH", None}:
                continue
            at = datetime.fromisoformat(row["at"])
            if not window_start <= at <= window_end:
                continue
            transfer = await _transfer(services, run_id, city_run, row["ref"])
            if transfer and _could_be_stolen_from(claims, transfer):
                extras.append(transfer)
                seen.add(transfer["ref"])
    if claimed > found_total:
        extras.sort(key=lambda transfer: abs(transfer["amount"] - (claimed - found_total)))
        picked = []
        still = claimed - found_total
        for transfer in extras:
            if still <= 0:
                break
            picked.append(transfer)
            still -= transfer["amount"]
        extras = picked
    return [*found, *extras]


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
    return any(other.transfer_ref == transfer_ref for other in others)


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
            await _send_action(services, case, request, Priority.NORMAL)
            waiting = True
        elif any(is_open(q) or answer_status(q) == "LATER" for q in questions):
            waiting = True
    return waiting
