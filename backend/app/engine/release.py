"""Handles a request to release a freeze: check the explanation, then release or refuse."""

import logging
import uuid
from datetime import datetime

from sqlalchemy import select

from app.city.errors import CityError
from app.city.rate_limit import Priority
from app.db.models import Action, Case, Decision, Freeze, RulePolicyRow
from app.engine.action_log import actions_of, answer_status, is_open
from app.engine.closing import close_case
from app.engine.freezing import active_freezes
from app.engine.handlers import Services
from app.engine.judgement import account_facts
from app.engine.lookups import city_run_of, city_time, look_up_account, look_up_transfers
from app.engine.opening import open_case
from app.engine.sending import send_action
from app.investigate.release_check import (
    ReleaseDecision,
    earlier_payments,
    find_frozen_payment,
    weigh_release,
)
from app.llm.contract import (
    BankRecord,
    CallerAnswerInput,
    CallerAnswerReading,
    LLMUnavailableError,
    Verdict,
)
from app.llm.fallback import FallbackLLMService
from app.rules.load import policies_for

logger = logging.getLogger(__name__)

MAX_RECORDS = 20


async def handle_release(services: Services, event, understanding) -> None:
    opened = await open_case(services, event, understanding, None, kind="RELEASE_REQUEST")
    async with services.sessions.begin() as session:
        case = await session.get_one(Case, opened.id)
        case.state = "VERIFYING"
    await resume_release(services, case, event.at, closing=False)


async def resume_release(services: Services, case: Case, at: datetime, *, closing: bool) -> None:
    """Take the next step. What was already asked and sent shows where the case stands."""
    releases = await actions_of(services, case.id, "RELEASE_FREEZE")
    if any(is_open(action) for action in releases):
        return  # The bank answers in 2 minutes, well before the run ends.
    if releases:
        released = any(answer_status(action) == "ACCEPTED" for action in releases)
        await _finish(services, case, at, released, _bank_answers(releases))
        return

    # Only the caller's own accounts, because they passed no check for any other.
    accounts = await _frozen_accounts(services, case)
    if not accounts:
        await _finish(services, case, at, False, "No freeze was found on the caller's accounts.")
        return
    answer = await _source_of_money(services, case)
    if answer is None and not closing:
        return
    reasons = []
    sent = False
    for account in accounts:
        for freeze in active_freezes(account):
            decision = await _decide_release(services, case, account, freeze, answer)
            reasons.append(decision.reason)
            sent = sent or decision.release
    if not sent:
        await _finish(services, case, at, False, ". ".join(reasons))


async def _finish(services: Services, case: Case, at: datetime, released: bool, note: str) -> None:
    outcome = "RELEASED" if released else "RELEASE_REFUSED"
    await close_case(services, case, at, outcome=outcome, note=note)


def _bank_answers(releases: list[Action]) -> str:
    answers = [
        f"{action.body['freeze_id']}: {answer_status(action) or action.status}"
        for action in releases
    ]
    return f"The bank's answers to our release requests: {', '.join(answers)}."


async def _frozen_accounts(services: Services, case: Case) -> list[dict]:
    city_run = await city_run_of(services, case.run_id)
    accounts = [
        await look_up_account(services, case.run_id, city_run, account_id)
        for account_id in case.customer_accounts
    ]
    return [account for account in accounts if active_freezes(account)]


async def _source_of_money(services: Services, case: Case) -> dict | None:
    """The caller's answer, empty if they have none. None while we wait for it."""
    questions = await actions_of(services, case.id, "ASK_CALLER", info="SOURCE_OF_MONEY")
    if not questions:
        request = {"type": "ASK_CALLER", "info": "SOURCE_OF_MONEY"}
        await send_action(services, case, request, Priority.NORMAL)
        return None
    question = questions[-1]
    if is_open(question) or answer_status(question) == "LATER":
        return None
    return question.result if answer_status(question) == "AVAILABLE" else {}


async def _decide_release(
    services: Services, case: Case, account: dict, freeze: dict, answer: dict | None
) -> ReleaseDecision:
    policies = await policies_for(services, case.run_id, account["bank"])
    rule = next((p for p in policies if p.action == "RELEASE"), None)
    city_run = await city_run_of(services, case.run_id)
    transfers = await look_up_transfers(services, case.run_id, city_run, account["account_id"])
    traces = await _our_traces(services, case.run_id, freeze["freeze_id"])
    payment = find_frozen_payment(freeze["amount"], traces, transfers)

    reading = None
    if rule is None:
        decision = ReleaseDecision(False, "This bank has no release rule in force", unsure=True)
    elif payment is None:
        decision = ReleaseDecision(False, "We can't tell which payment was frozen", unsure=True)
    else:
        if answer and answer.get("text"):
            reading = await _compare(services, case, answer["text"], payment, transfers)
        arrived_at = datetime.fromisoformat(payment["at"])
        facts = account_facts(account, transfers, payment["amount"], arrived_at)
        decision = weigh_release(rule, payment, facts, reading)

    statement_id = (answer or {}).get("evidence_id")
    found = [account["account_id"], payment and payment["ref"], statement_id]
    evidence = [item for item in found if item]
    await _record(services, case, account, freeze, rule, decision, evidence, reading)
    if decision.release:
        request = {
            "type": "RELEASE_FREEZE",
            "freeze_id": freeze["freeze_id"],
            "reason": f"{rule.basis}: {decision.reason}.",
            "evidence": evidence,
        }
        await send_action(services, case, request, Priority.FREEZE)
    return decision


async def _our_traces(services: Services, run_id: uuid.UUID, freeze_id: str) -> list[str]:
    """The payments that we named when we asked for this freeze. None for an earlier shift's."""
    async with services.sessions() as session:
        evidence = await session.scalar(
            select(Freeze.evidence).where(
                Freeze.run_id == run_id, Freeze.city_freeze_id == freeze_id
            )
        )
    return evidence or []


async def _compare(
    services: Services, case: Case, text: str, payment: dict, transfers: list[dict]
) -> CallerAnswerReading:
    """Compare the caller's words with the frozen payment, its sender's past and recent ones."""
    chosen = [payment, *earlier_payments(payment, transfers)[:MAX_RECORDS], *transfers]
    rows = list({row["ref"]: row for row in chosen}.values())[:MAX_RECORDS]
    sender = await _owner_name(services, case, payment.get("other"))
    question = CallerAnswerInput(
        info="SOURCE_OF_MONEY",
        text=text,
        asked_at=case.opened_at,
        records=[
            BankRecord(
                id=row["ref"],
                at=datetime.fromisoformat(row["at"]),
                direction=row["dir"],
                amount=row["amount"],
                other=sender
                if sender and row.get("other") == payment["other"]
                else row.get("other") or "Unknown",
                memo=row.get("memo") or "",
            )
            for row in rows
        ],
    )
    try:
        return (await services.llm.read_caller_answer(question)).output
    except LLMUnavailableError:
        return (await FallbackLLMService().read_caller_answer(question)).output


async def _owner_name(services: Services, case: Case, account_id: str | None) -> str | None:
    """People name who paid them, but a transfer shows only an account id."""
    if account_id in {None, "CASH"}:
        return None
    city_run = await city_run_of(services, case.run_id)
    try:
        return (await look_up_account(services, case.run_id, city_run, account_id)).get("owner")
    except CityError as error:
        logger.warning("Could not look up the sender: %s", error)
        return None


async def _record(
    services: Services,
    case: Case,
    account: dict,
    freeze: dict,
    rule: RulePolicyRow | None,
    decision: ReleaseDecision,
    evidence: list[str],
    reading: CallerAnswerReading | None,
) -> None:
    result = "Release" if decision.release else "Not released"
    explanation = f" {reading.summary}" if reading else ""
    async with services.sessions.begin() as session:
        session.add(
            Decision(
                run_id=case.run_id,
                case_id=case.id,
                at=await city_time(services, case.run_id),
                type="RELEASE",
                verdict=Verdict.INNOCENT if decision.release else Verdict.UNCLEAR,
                reason=f"{result}: {decision.reason}.{explanation}",
                account_id=account["account_id"],
                amount=freeze["amount"],
                basis=rule.basis if rule else None,
                evidence=evidence,
                signals=[],
                unsure=decision.unsure,
                decided_by="CODE_AND_LLM" if reading else "CODE",
            )
        )
