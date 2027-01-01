"""Handles what arrives about a case: messages, answers, results and transfers."""

import logging

from sqlalchemy import select

from app.city.errors import CityError
from app.db.models import Action, Case, CaseMessage, Freeze, MoneyFlow, RulePolicyRow
from app.engine.answers import apply_answer, keep_statement
from app.engine.closing import close_case
from app.engine.files import adopt_police_report, read_attachments
from app.engine.handlers import Services
from app.engine.lookups import look_up_transfer
from app.engine.missing_transfer import covered_elsewhere, transfer_from_message
from app.engine.opening import open_case
from app.engine.privacy import safe_reply
from app.engine.questions import answer_from_documents
from app.engine.recover import apply_request_list, list_requests
from app.engine.release import handle_release
from app.engine.theft import continue_case, investigate, note_step
from app.engine.triage import (
    looks_like_question,
    looks_like_release,
    looks_like_theft,
    reply_language,
)
from app.llm.contract import Intent, Language, MessageUnderstanding, StoryType
from app.rules.load import load_run_documents

logger = logging.getLogger(__name__)

NOT_A_THEFT = {
    Language.BANGLA: "আপনার বার্তা পেয়েছি। এটি চুরির অভিযোগ হিসেবে দেখা যায়নি।",
    Language.BANGLISH: "Apnar message peyechi. Eta churir ovijog hisebe dekha jayni.",
    Language.ENGLISH: "We received your message. It does not look like a theft report.",
}


async def handle_message(services: Services, event) -> None:
    payload = event.payload
    understanding = await services.read_ahead.result(event.run_id, payload)
    transfer = None
    if payload.get("transfer_ref"):
        transfer = await look_up_transfer(
            services, event.run_id, payload["run_id"], payload["transfer_ref"]
        )
    left_caller = bool(transfer and transfer["from_account"] in payload["customer"]["accounts"])
    intent = understanding.intent
    text = payload["text"]
    if _reports_theft(understanding, text, left_caller):
        if not left_caller:
            transfer = await transfer_from_message(services, event.run_id, payload, understanding)
        await _handle_theft(services, event, understanding, transfer)
    elif intent == Intent.RELEASE_REQUEST or looks_like_release(text):
        await handle_release(services, event, understanding)
    else:
        language = reply_language(text, understanding.language)
        if intent == Intent.QUESTION or looks_like_question(text):
            answer = await answer_from_documents(services, event.run_id, payload, language)
        else:
            answer = NOT_A_THEFT[Language(language)]
        await _reply(services, payload, answer, language)


def _reports_theft(understanding: MessageUnderstanding, text: str, left_caller: bool) -> bool:
    """Code reads the words itself when the models are down or unsure.

    `left_caller` says that the message names a transfer out of the caller's own account. That
    alone proves nothing: people also ask whether their payment arrived.
    """
    if understanding.story in {StoryType.GOODS_DISPUTE, StoryType.PRIVATE_DISPUTE}:
        return False
    if understanding.intent == Intent.THEFT_REPORT or (left_caller and looks_like_theft(text)):
        return True
    if understanding.intent != Intent.UNCLEAR:
        return False
    if left_caller:
        return not looks_like_question(text)
    return looks_like_theft(text) and not looks_like_release(text)


async def _handle_theft(
    services: Services, event, understanding: MessageUnderstanding, transfer: dict | None
) -> None:
    payload = event.payload
    case = await open_case(services, event, understanding, transfer)
    files = payload.get("attachments") or []
    await read_attachments(services, event.run_id, payload["run_id"], case.id, files)
    if transfer is None:
        if not case.transfer_ref:
            await note_step(services, case, event.at, "LOOKUP", "No transfer is known yet")
        await adopt_police_report(services, case.id)
        await continue_case(services, case.id, event.at)
    elif await covered_elsewhere(services, case, transfer["ref"]):
        await close_case(services, case, event.at, outcome="DUPLICATE")
    elif transfer["ref"] in case.more_transfers:
        await continue_case(services, case.id, event.at)
    else:
        await investigate(services, case, transfer, event.at)


async def _reply(services: Services, payload: dict, text: str, language: str) -> None:
    accounts = payload["customer"]["accounts"]
    text = safe_reply(text, language=language, customer_accounts=accounts, owner=True)
    try:
        await services.city.reply(payload["run_id"], payload["id"], text)
    except CityError as error:
        logger.warning("Could not reply to %s: %s", payload["id"], error)


async def handle_action_result(services: Services, event) -> None:
    result = event.payload["result"]
    async with services.sessions.begin() as session:
        action = await session.scalar(
            select(Action).where(
                Action.run_id == event.run_id,
                Action.city_action_id == event.payload["action_id"],
            )
        )
        if action is None:
            return
        await apply_answer(session, action, result, event.at)
    city_run = event.payload["run_id"]
    files = result.get("attachments") or []
    await read_attachments(services, event.run_id, city_run, action.case_id, files)
    await adopt_police_report(services, action.case_id)
    if action.type == "LIST_REQUESTS":
        if await apply_request_list(services, action.case_id, result.get("requests") or []):
            await list_requests(services, action.case_id)
    if action.type == "REQUEST_FREEZE" and result.get("reason") == "BASIS_INVALID":
        await _reload_rules(services, event.run_id, city_run, action.body["basis"])
    await continue_case(services, action.case_id, event.at)


async def _reload_rules(services: Services, run_id, city_run: str, basis: str) -> None:
    """A bank refused a document that we believed in, so read its documents again."""
    async with services.sessions() as session:
        believed = await session.scalar(
            select(RulePolicyRow.id)
            .where(RulePolicyRow.run_id == run_id, RulePolicyRow.basis == basis)
            .limit(1)
        )
    if believed is not None:
        await load_run_documents(services, run_id, city_run)


async def handle_caller_update(services: Services, event) -> None:
    payload = event.payload
    async with services.sessions.begin() as session:
        link = await session.get(CaseMessage, (event.run_id, payload["message_id"]))
        if link is None:
            return
        case = await session.get_one(Case, link.case_id)
        keep_statement(case, payload.get("info"), payload)
        await _answer_question(session, case, payload)
    files = payload.get("attachments") or []
    await read_attachments(services, event.run_id, payload["run_id"], case.id, files)
    await adopt_police_report(services, case.id)
    await continue_case(services, case.id, event.at)


async def _answer_question(session, case: Case, payload: dict) -> None:
    """A late answer belongs to the question that the caller first answered with LATER."""
    question = await session.scalar(
        select(Action)
        .where(
            Action.case_id == case.id,
            Action.type == "ASK_CALLER",
            Action.body["info"].astext == payload.get("info"),
        )
        .order_by(Action.created_at.desc())
        .limit(1)
    )
    if question is not None:
        answer = {name: payload.get(name) for name in ("evidence_id", "text", "attachments")}
        question.status = "DONE"
        question.result = {"status": "AVAILABLE", **answer}


async def handle_transfer_seen(services: Services, event) -> None:
    account = event.payload["account_id"]
    async with services.sessions() as session:
        case_ids = set(
            await session.scalars(
                select(MoneyFlow.case_id).where(
                    MoneyFlow.run_id == event.run_id, MoneyFlow.account_id == account
                )
            )
        )
    for case_id in case_ids:
        await continue_case(services, case_id, event.at)
    logger.info("Saw transfer %s on %s", event.payload["transfer"].get("ref"), account)


async def handle_freeze_lapsed(services: Services, event) -> None:
    async with services.sessions.begin() as session:
        freeze = await session.scalar(
            select(Freeze).where(
                Freeze.run_id == event.run_id,
                Freeze.city_freeze_id == event.payload["freeze_id"],
            )
        )
        if freeze is None:
            return
        freeze.status = "LAPSED"
        case = await session.get_one(Case, freeze.case_id)
        case.amount_frozen = max(case.amount_frozen - freeze.amount, 0)
    await continue_case(services, freeze.case_id, event.at)
