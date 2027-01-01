"""Closes a case: the outcome, the message to the caller and the report to the bank."""

import logging
from datetime import datetime

from sqlalchemy import select

from app.city.errors import CityError
from app.db.models import Case, Decision, Freeze, MoneyFlow, Run
from app.engine.handlers import Services
from app.engine.privacy import safe_reply
from app.engine.trail import stolen_transfers
from app.llm.contract import ClosingInput, ClosingTexts, Language, LLMUnavailableError, Verdict
from app.llm.fallback import FallbackLLMService

logger = logging.getLogger(__name__)

# What a caller may be told when a case ends without a freeze of their own money to report.
CALLER_NOTES = {
    "DUPLICATE": "The report was received. It is already being handled",
    "RELEASED": "The money that was blocked on the account is free to use again",
    "RELEASE_REFUSED": "The money stays blocked for now",
}
NOT_THE_OWNER = "The report was received. Only the account's owner can be told more"
NEXT_STEPS = {
    "RELEASE_REFUSED": [
        "To challenge this, visit your bank with proof of where the money came from"
    ],
    "RECOVERED": ["Ask your bank how the blocked money can be given back"],
    "PARTIAL": ["Ask your bank how the blocked money can be given back"],
}


async def close_case(
    services: Services, case: Case, at: datetime, *, outcome: str | None = None, note: str = ""
) -> None:
    """`outcome` is calculated from the freezes, unless it was already decided elsewhere."""
    async with services.sessions() as session:
        case = await session.get_one(Case, case.id)
        freezes = list(await session.scalars(select(Freeze).where(Freeze.case_id == case.id)))
    permanent = sum(f.amount for f in freezes if f.kind == "PERMANENT" and f.status == "ACTIVE")
    if case.closed_at:
        await _close_again(services, case, permanent)
        return
    outcome = outcome or await _theft_outcome(services, case, permanent)
    owner = await _is_owner(services, case)
    language = case.language if case.language in set(Language) else Language.ENGLISH
    closing = ClosingInput(
        language=language,
        outcome=outcome,
        caller_facts=_caller_facts(case, outcome, permanent) if owner else [NOT_THE_OWNER],
        bank_facts=[fact for fact in _bank_facts(case, outcome, permanent, note) if fact],
        next_steps=NEXT_STEPS.get(outcome, []) if owner else [],
    )
    texts = await _write(services, closing)
    message = safe_reply(
        texts.message_to_caller,
        language=language,
        customer_accounts=list(case.customer_accounts or []),
        owner=owner,
    )
    refs = [ref for ref in [case.transfer_ref, *case.more_transfers] if ref]
    body = {
        "outcome": outcome,
        "message_to_caller": message,
        "report_to_bank": texts.report_to_bank,
        "evidence": [*refs, *(f.city_freeze_id for f in freezes)],
    }
    if not await _close_in_city(services, case, body, at):
        return
    async with services.sessions.begin() as session:
        stored = await session.get_one(Case, case.id)
        stored.state = "CLOSED"
        stored.outcome = outcome
        stored.amount_frozen = permanent
        stored.closed_at = at
        stored.message_to_caller = message
        stored.report_to_bank = texts.report_to_bank
    logger.info("Closed %s as %s", case.city_case_id, outcome)


def _caller_facts(case: Case, outcome: str, permanent: int) -> list[str]:
    """Blocked is not returned. A victim must never read that the money is back."""
    stolen = case.amount_stolen
    not_returned = "It is not back in your account yet"
    if outcome in CALLER_NOTES:
        return [CALLER_NOTES[outcome]]
    if outcome == "RECOVERED":
        return [
            f"All {stolen} Tk that was stolen from you is now blocked, so nobody can move it"
        ] + [not_returned]
    if outcome == "PARTIAL":
        return [
            f"{permanent} Tk of the {stolen} Tk that was stolen from you is now blocked",
            not_returned,
            "We could not block the rest",
        ]
    if outcome == "LOST":
        return [f"We could not block any of the {stolen} Tk that was stolen from you"]
    if stolen:
        return ["We found no sign of theft in this payment, so no money was blocked"]
    return ["The bank's records show no transfer that fits this report"]


def _bank_facts(case: Case, outcome: str, permanent: int, note: str) -> list[str]:
    if outcome in CALLER_NOTES:
        return [note, case.summary]
    return [
        f"Stolen {case.amount_stolen} Tk.",
        f"Permanently frozen {permanent} Tk.",
        note,
        case.summary,
    ]


async def _write(services: Services, closing: ClosingInput) -> ClosingTexts:
    try:
        return (await services.llm.write_closing(closing)).output
    except LLMUnavailableError:
        # The stand-in can't translate next steps. Its own text sends the caller to the bank.
        plain = closing.model_copy(update={"next_steps": []})
        return (await FallbackLLMService().write_closing(plain)).output


async def _is_owner(services: Services, case: Case) -> bool:
    """A relative may report a theft, but only the owner hears about the money."""
    thefts = await stolen_transfers(services, case) if case.kind == "THEFT" else []
    if not thefts:
        return bool(case.customer_accounts)
    return thefts[0].from_account in case.customer_accounts


async def _close_in_city(services: Services, case: Case, body: dict, at: datetime) -> bool:
    """False if the city refused and we should try again. After the run ends it takes nothing."""
    async with services.sessions() as session:
        run = await session.get_one(Run, case.run_id)
    if run.ends_at and at >= run.ends_at:
        return True
    try:
        await services.city.close_case(run.city_run_id, case.city_case_id, body)
    except CityError as error:
        logger.warning("City would not close %s: %s", case.city_case_id, error)
        return error.code in {"RUN_FINISHED", "CASE_CLOSED"}
    return True


async def _theft_outcome(services: Services, case: Case, permanent: int) -> str:
    if not case.amount_stolen:
        return "REJECTED"
    if permanent >= case.amount_stolen:
        return "RECOVERED"
    if permanent:
        return "PARTIAL"
    return "REJECTED" if await _receiver_is_innocent(services, case) else "LOST"


async def _receiver_is_innocent(services: Services, case: Case) -> bool:
    """Did the caller pay an honest account that still holds the money? Then it was no theft.

    An honest account further along the trail doesn't count: a thief may have paid it.
    """
    async with services.sessions() as session:
        flows = await session.scalars(select(MoneyFlow).where(MoneyFlow.case_id == case.id))
        receiver = next((flow for flow in flows if case.transfer_ref in flow.traces), None)
    if receiver is None or receiver.left <= 0:
        return False
    async with services.sessions() as session:
        verdict = await session.scalar(
            select(Decision.verdict)
            .where(Decision.case_id == case.id, Decision.account_id == receiver.account_id)
            .order_by(Decision.at.desc())
            .limit(1)
        )
    return verdict == Verdict.INNOCENT


async def _close_again(services: Services, case: Case, permanent: int) -> None:
    """After a rule change. The caller has their answer already, and the city takes only one."""
    async with services.sessions.begin() as session:
        stored = await session.get_one(Case, case.id)
        stored.state = "CLOSED"
        stored.amount_frozen = permanent
