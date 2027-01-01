"""A potential theft: payments that add up to the claimed amount, when no single one matches it.

We flag it and ask the caller who they paid. Only their answer turns it into a theft we act on.
"""

import re
from datetime import datetime

from app.db.models import Case
from app.engine.handlers import Services
from app.engine.lookups import city_run_of, look_up_account, look_up_transfers
from app.engine.missing_transfer import (
    RECENT,
    SAME_THEFT,
    SMALLEST_PART,
    Claims,
    covered_elsewhere,
)
from app.engine.theft_evidence import note_if_changed
from app.investigate.combined import adding_up
from app.llm.checks import mentions

FLAG = "POTENTIAL_THEFT"
SHOPS = {"MERCHANT", "BUSINESS"}


async def potential_theft(services: Services, case: Case, claims: Claims) -> list[list[dict]]:
    """Sets of the caller's payments that fit the claimed amount together, closest first."""
    if claims.for_someone_else or not claims.amounts:
        return []
    city_run = await city_run_of(services, case.run_id)
    rows = [
        row
        for account in claims.accounts
        for row in await look_up_transfers(services, case.run_id, city_run, account)
    ]
    candidates = [row for row in rows if _could_be_a_part(row, rows, claims)]
    found = adding_up(candidates, claims.amounts, SAME_THEFT)
    receivers = {part["other"] for parts in found for part in parts}
    shops = {  # Shopping on the same evening
        receiver
        for receiver in receivers
        if (await look_up_account(services, case.run_id, city_run, receiver)).get("type") in SHOPS
    }
    handled = {
        part["ref"]
        for parts in found
        for part in parts
        if await covered_elsewhere(services, case, part["ref"])
    }
    return [
        parts
        for parts in found
        if not any(part["other"] in shops or part["ref"] in handled for part in parts)
    ]


async def confirmed_parts(
    services: Services, case: Case, found: list[list[dict]], said: str
) -> list[dict] | None:
    """The first set with a receiver that the caller named, by account id or owner's name."""
    if not said.strip():
        return None
    city_run = await city_run_of(services, case.run_id)
    for parts in found:
        for part in parts:
            if await named_by_caller(services, case.run_id, city_run, part["other"], said):
                return parts
    return None


async def flag(services: Services, case: Case, parts: list[dict]) -> None:
    title = f"Potential theft: {describe(parts)} add up to the amount the caller named. We ask "
    title += "the caller who received the money before we act."
    await note_if_changed(services, case, FLAG, title)


def describe(parts: list[dict]) -> str:
    return "Payments " + ", ".join(f"{part['ref']} ({part['amount']} Tk)" for part in parts)


async def named_by_caller(
    services: Services, run_id, city_run: str, account: str, said: str
) -> bool:
    """Did the caller name this account, by its id or its owner's name?"""
    if mentions(said, account):
        return True
    owner = (await look_up_account(services, run_id, city_run, account)).get("owner") or ""
    words = owner.casefold().split()
    if not words:
        return False
    text = said.casefold()
    first_name = len(words[0]) >= 3 and re.search(rf"\b{re.escape(words[0])}\b", text)
    return owner.casefold() in text or bool(first_name)


def _could_be_a_part(row: dict, rows: list[dict], claims: Claims) -> bool:
    """A sizeable payment to an account that the caller had never paid before."""
    at = _left_at(row)
    known = {other.get("other") for other in rows if _left_at(other) < at - SAME_THEFT}
    return (
        row["dir"] == "OUT"
        and row["amount"] >= SMALLEST_PART
        and row.get("other") not in {None, "CASH", *claims.accounts, *known}
        and not row.get("dealt_before")
        and claims.reported_at - RECENT <= at <= claims.reported_at
    )


def _left_at(row: dict) -> datetime:
    return datetime.fromisoformat(row["at"])
