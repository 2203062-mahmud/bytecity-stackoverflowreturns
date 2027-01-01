"""Handles a theft report: open a case, trace the money, freeze what the rules allow."""

import asyncio
import logging
import sys
import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.city.errors import CityError, OutcomeUnknownError
from app.city.rate_limit import Priority
from app.db.models import (
    Action,
    Case,
    CaseMessage,
    Decision,
    Freeze,
    MoneyFlow,
    RulePolicyRow,
    Run,
    SeenAccount,
    SeenTransfer,
    Timeline,
)
from app.engine.accepted_freeze import record_accepted_freeze
from app.engine.action_log import (
    actions_of,
    answer_status,
    approval_for,
    is_open,
    may_escalate,
    refusals_of,
)
from app.engine.clock import CLOSING_WINDOW, RENEW_BEFORE, city_clock
from app.engine.files import read_attachments
from app.engine.handlers import Services
from app.engine.judgement import Judgement, judge_account
from app.engine.llm_cost import give_to_case, with_cost
from app.engine.privacy import safe_reply
from app.engine.questions import answer_from_documents
from app.engine.triage import (
    looks_like_question,
    looks_like_release,
    looks_like_theft,
    reply_language,
)
from app.investigate.ledger import Holding, merge_holdings, share_remaining, trace
from app.investigate.signals import AccountFacts
from app.llm.contract import (
    ClosingInput,
    Intent,
    Language,
    LLMUnavailableError,
    MessageInput,
    MessageUnderstanding,
    StoryType,
    Verdict,
)
from app.llm.fallback import FallbackLLMService
from app.rules.gate import FreezePlan, GateRefusal, plan_freeze, split_amounts
from app.rules.load import channels_for, load_run_documents, policies_for
from app.rules.refusals import Refusal, allowed_policies, needs_approval, next_request

logger = logging.getLogger(__name__)

# What a caller may be told when a case ends without a freeze of their own money to report.
CALLER_NOTES = {
    "DUPLICATE": "The report was received. It is already being handled",
    "RELEASED": "The money that was blocked on the account is free to use again",
    "RELEASE_REFUSED": "The money stays blocked for now",
}
NEXT_STEPS = {
    "RELEASE_REFUSED": [
        "To challenge this, visit your bank with proof of where the money came from"
    ],
}

CONFIRM_WITHOUT_REPORT = 25000  # Above this, making a freeze permanent needs a police report.

THEFT_STORIES = {
    StoryType.UNAUTHORISED,
    StoryType.TRICKED,
    StoryType.CODE_SHARED,
}


async def handle_message(services: Services, event) -> None:
    payload = event.payload
    understanding = await _understand(services, event.run_id, payload)
    transfer = None
    if payload.get("transfer_ref"):
        transfer = await _transfer(
            services, event.run_id, payload["run_id"], payload["transfer_ref"]
        )

    owner_accounts = set(payload["customer"]["accounts"])
    left_caller = bool(transfer and transfer["from_account"] in owner_accounts)
    theft = _reports_theft(understanding, payload["text"], left_caller)
    if understanding.story in {StoryType.GOODS_DISPUTE, StoryType.PRIVATE_DISPUTE}:
        theft = False
    language = reply_language(payload["text"], understanding.language)

    if not theft and (
        understanding.intent == Intent.RELEASE_REQUEST or looks_like_release(payload["text"])
    ):
        from app.engine.release import handle_release

        await handle_release(services, event, payload, understanding)
        return
    if not theft and (
        understanding.intent == Intent.QUESTION or looks_like_question(payload["text"])
    ):
        text = await answer_from_documents(services, event.run_id, payload, language)
        text = safe_reply(
            text,
            language=language,
            customer_accounts=payload["customer"]["accounts"],
            owner=True,
        )
        try:
            await services.city.reply(payload["run_id"], payload["id"], text)
        except CityError as error:
            logger.warning("Could not reply to %s: %s", payload["id"], error)
        return
    if not theft:
        await _reply_without_case(services, payload, language)
        return

    from app.engine.missing_transfer import covered_elsewhere, transfer_from_message

    if not left_caller:
        transfer = await transfer_from_message(services, event.run_id, payload, understanding)
    case = await _open_case(services, event, payload, understanding, transfer)
    if payload.get("attachments"):
        await read_attachments(
            services,
            event.run_id,
            payload["run_id"],
            case.id,
            payload["attachments"],
        )
    if transfer is None:
        await _note(services, case, event.at, "LOOKUP", "The claimed transfer was not found")
        await _continue(services, case.id, event.at)
        return
    if await covered_elsewhere(services, case, transfer["ref"]):
        await _close(services, case, [], [], event.at, outcome="DUPLICATE")
        return
    await _investigate(services, case, transfer, event.at)


def _reports_theft(understanding: MessageUnderstanding, text: str, left_caller: bool) -> bool:
    """Code reads the words itself when the models are down or unsure.

    `left_caller` says that the message names a transfer out of the caller's own account. That
    alone proves nothing: people also ask whether their payment arrived.
    """
    if understanding.intent == Intent.THEFT_REPORT or (left_caller and looks_like_theft(text)):
        return True
    if understanding.intent != Intent.UNCLEAR:
        return False
    if left_caller:
        return not looks_like_question(text)
    return looks_like_theft(text) and not looks_like_release(text)


async def handle_action_result(services: Services, event) -> None:
    action_id = event.payload["action_id"]
    result = event.payload["result"]
    async with services.sessions.begin() as session:
        action = await session.scalar(
            select(Action).where(Action.run_id == event.run_id, Action.city_action_id == action_id)
        )
        if action is None:
            return
        action.status = "DONE"
        action.result = result
        case = await session.get_one(Case, action.case_id)
        listed = action.type == "LIST_REQUESTS"
        refused_basis = None
        if action.type == "REQUEST_FREEZE" and result.get("reason") == "BASIS_INVALID":
            refused_basis = action.body["basis"]
        files = []
        is_police_report = action.body.get("info") == "POLICE_REPORT"
        if action.type == "ASK_CALLER" and result.get("status") == "AVAILABLE":
            files = result.get("attachments") or []
            _keep_statement(case, action.body["info"], result)
        if action.type == "CONFIRM_FREEZE" and result.get("status") == "ACCEPTED":
            freeze = await session.scalar(
                select(Freeze).where(
                    Freeze.run_id == event.run_id,
                    Freeze.city_freeze_id == action.body.get("freeze_id"),
                )
            )
            if freeze:
                freeze.kind = "PERMANENT"
                freeze.status = "ACTIVE"
                freeze.basis = action.body["basis"]
                freeze.evidence = action.body["evidence"]
                freeze.expires_at = None
        if action.type == "RELEASE_FREEZE" and result.get("status") == "ACCEPTED":
            freeze = await session.scalar(
                select(Freeze).where(
                    Freeze.run_id == event.run_id,
                    Freeze.city_freeze_id == action.body.get("freeze_id"),
                )
            )
            if freeze:
                freeze.status = "RELEASED"
        if action.type == "REQUEST_FREEZE" and result.get("status") == "ACCEPTED":
            await record_accepted_freeze(session, action, event.at)
        case_id = case.id
        city_run_id = event.payload["run_id"]
    if files:
        readings = await read_attachments(services, event.run_id, city_run_id, case_id, files)
        if is_police_report and not readings[0].matches_records:
            async with services.sessions.begin() as session:
                stored = await session.get_one(Case, case_id)
                stored.police_report_id = None
    if listed:
        from app.engine.recover import apply_request_list, list_requests

        if await apply_request_list(services, case_id, result.get("requests") or []):
            await list_requests(services, case_id)
    if refused_basis:
        await _reload_rules(services, event.run_id, city_run_id, refused_basis)
    await _continue(services, case_id, event.at)


def _keep_statement(case: Case, info: str, answer: dict) -> None:
    """Remember the id of what the caller sent, to use it as evidence."""
    if info == "POLICE_REPORT":
        files = answer.get("attachments") or []
        case.police_report_id = files[0]["id"] if files else answer.get("evidence_id")
    elif answer.get("evidence_id"):
        case.statement_id = answer["evidence_id"]


async def _reload_rules(services: Services, run_id: uuid.UUID, city_run: str, basis: str) -> None:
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
        _keep_statement(case, payload.get("info"), payload)
        await _answer_question(session, case, payload)
        case_id = case.id
        city_run = payload["run_id"]
        attachments = payload.get("attachments") or []
    if attachments:
        readings = await read_attachments(services, event.run_id, city_run, case_id, attachments)
        if payload.get("info") == "POLICE_REPORT" and readings and not readings[0].matches_records:
            logger.warning("Police report %s does not match the case records", readings[0].id)
            async with services.sessions.begin() as session:
                stored = await session.get_one(Case, case_id)
                stored.police_report_id = None
    await _continue(services, case_id, event.at)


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
    payload = event.payload
    transfer = payload["transfer"]
    async with services.sessions() as session:
        flows = (
            await session.scalars(
                select(MoneyFlow).where(
                    MoneyFlow.run_id == event.run_id, MoneyFlow.account_id == payload["account_id"]
                )
            )
        ).all()
        case_ids = {flow.case_id for flow in flows}
    for case_id in case_ids:
        async with services.sessions() as session:
            case = await session.get_one(Case, case_id)
            transfer = None
            if case.transfer_ref:
                transfer = await session.get(SeenTransfer, (case.run_id, case.transfer_ref))
        if transfer is not None:
            await _investigate(
                services,
                case,
                {
                    "ref": transfer.ref,
                    "at": transfer.at.isoformat(),
                    "amount": transfer.amount,
                    "from_account": transfer.from_account,
                    "to_account": transfer.to_account,
                    "to_bank": transfer.to_bank,
                },
                event.at,
            )
        else:
            await _continue(services, case_id, event.at)
    logger.info("Saw transfer %s on %s", payload["transfer"].get("ref"), payload["account_id"])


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
        case_id = case.id
    await _continue(services, case_id, event.at)


async def _investigate(services: Services, case: Case, transfer: dict, at: datetime) -> None:
    transfers = await _stolen_transfers(services, case, transfer)
    holdings = await _follow_all(services, case, transfers)
    stolen = sum(item["amount"] for item in transfers)
    victims = {item["from_account"] for item in transfers}
    async with services.sessions.begin() as session:
        stored = await session.get_one(Case, case.id)
        stored.amount_stolen = stolen
        stored.transfer_ref = transfers[0]["ref"]
        stored.state = "INVESTIGATING"
        await _save_trail(session, case, victims, holdings)
    await _share_accounts(services, case)
    if not case.asked_how:
        await _ask(services, case, "HOW_IT_HAPPENED")
    await _continue(services, case.id, at)


async def continue_case(
    services: Services, case_id: uuid.UUID, at: datetime, *, closing: bool = False
) -> None:
    await _continue(services, case_id, at, closing=closing)


async def _continue(
    services: Services, case_id: uuid.UUID, at: datetime, *, closing: bool = False
) -> None:
    async with services.sessions() as session:
        case = await session.get_one(Case, case_id)
        if case.state == "CLOSED":
            return
        if case.kind == "RELEASE_REQUEST":
            release_case = case
        else:
            release_case = None
        run = await session.get_one(Run, case.run_id)
        flows = list(await session.scalars(select(MoneyFlow).where(MoneyFlow.case_id == case_id)))
        pending = await session.scalar(
            select(func.count()).where(
                Action.case_id == case_id,
                Action.status.in_(["SENT", "UNKNOWN", "PENDING"]),
                Action.type.in_(["REQUEST_FREEZE", "CONFIRM_FREEZE", "RELEASE_FREEZE", "ESCALATE"]),
            )
        )
    if run.status == "ENDED" and not closing:
        return
    if release_case is not None:
        from app.engine.release import resume_release

        await resume_release(services, release_case, at, closing=closing)
        return

    if not flows and not await _known_transfer(services, case):
        from app.engine.missing_transfer import identify_theft

        await identify_theft(services, case, at, closing=closing)
        return

    clock = city_clock(run)
    city_now = clock.now(datetime.now(UTC)) if clock else at
    await _refresh_trail(services, case)
    async with services.sessions() as session:
        case = await session.get_one(Case, case_id)
        flows = list(await session.scalars(select(MoneyFlow).where(MoneyFlow.case_id == case_id)))

    # Judge only accounts with money that is not frozen yet, or the record could contradict a
    # freeze. They are judged at the same time, so a clear one never waits for the models.
    at_risk = [
        flow
        for flow in flows
        if flow.left > await _covered_amount(services, case.id, flow.account_id)
    ]
    for judging in asyncio.as_completed([_judge(services, case, flow) for flow in at_risk]):
        flow, judgement = await judging
        city_now = clock.now(datetime.now(UTC)) if clock else at
        await _act_on(services, case, flow, judgement, city_now, closing=closing)

    async with services.sessions() as session:
        case = await session.get_one(Case, case_id)
        freezes = list(await session.scalars(select(Freeze).where(Freeze.case_id == case_id)))
        flows = list(await session.scalars(select(MoneyFlow).where(MoneyFlow.case_id == case_id)))
        pending = await session.scalar(
            select(func.count()).where(
                Action.case_id == case_id,
                Action.status.in_(["SENT", "UNKNOWN", "PENDING"]),
                Action.type.in_(["REQUEST_FREEZE", "CONFIRM_FREEZE", "RELEASE_FREEZE", "ESCALATE"]),
            )
        )
    from app.engine.rule_change import confirm_reviewed_freezes

    await _confirm_ready_freezes(services, case, freezes, city_now)
    await confirm_reviewed_freezes(services, case, freezes)
    async with services.sessions() as session:
        freezes = list(await session.scalars(select(Freeze).where(Freeze.case_id == case_id)))
    unsettled = any(
        f.status == "UNDER_REVIEW" or (f.kind == "TEMPORARY" and f.status == "ACTIVE")
        for f in freezes
    )
    frozen_on = {}
    for freeze in freezes:
        if freeze.status == "ACTIVE":
            frozen_on[freeze.account_id] = frozen_on.get(freeze.account_id, 0) + freeze.amount
    moving = any(flow.left > frozen_on.get(flow.account_id, 0) for flow in flows)
    closing_window = bool(run.ends_at and city_now >= run.ends_at - CLOSING_WINDOW)
    if (pending or unsettled) and not closing:
        return
    if moving and not closing_window and not closing:
        return
    await _close(services, case, freezes, flows, at)


async def _judge(services: Services, case: Case, flow: MoneyFlow) -> tuple[MoneyFlow, Judgement]:
    account = await _account(
        services, case.run_id, await _city_run(services, case.run_id), flow.account_id
    )
    transfers = await _account_transfers(
        services, case.run_id, await _city_run(services, case.run_id), flow.account_id
    )
    facts = account_facts(account, transfers, flow.received, flow.arrived_at)
    return flow, await judge_account(services, case, flow, facts)


def account_facts(
    account: dict, transfers: list[dict], received: int, arrived_at: datetime
) -> AccountFacts:
    return AccountFacts(
        account_id=account["account_id"],
        account_type=account.get("type") or "",
        view=account.get("view") or "FULL",
        monthly=account.get("monthly") or [],
        transfers=transfers,
        stolen_received=received,
        arrived_at=arrived_at,
        phone=account.get("phone"),
        sim_changed=account.get("sim_changed"),
        opened=account.get("opened"),
    )


async def _act_on(
    services: Services,
    case: Case,
    flow: MoneyFlow,
    judgement: Judgement,
    city_now: datetime,
    *,
    closing: bool = False,
) -> None:
    """Freeze the traced money if the judgement and the bank's rules allow it."""
    freeze = judgement.freeze or (
        closing and judgement.unsure and judgement.verdict is not Verdict.INNOCENT and flow.left > 0
    )
    if not freeze:
        if judgement.verdict is Verdict.UNCLEAR:
            await _watch(services, case, flow.account_id)
        await _decide(services, case, flow, judgement)
        return

    policies = await policies_for(services, case.run_id, flow.bank)
    channels = await channels_for(services, case.run_id, flow.bank)
    refusals = await refusals_of(services, case.id, "REQUEST_FREEZE", account_id=flow.account_id)
    covered = await _covered_amount(services, case.id, flow.account_id)
    remaining = flow.left - covered
    if any(refusal.reason == "INSUFFICIENT_BALANCE" for refusal in refusals):
        remaining = min(remaining, await _unfrozen_balance(services, case, flow.account_id))
    if remaining <= 0:
        return
    already = covered > 0
    for part in split_amounts(remaining, policies):
        approval = await approval_for(services, case.id, flow.account_id, part)
        rules = allowed_policies(
            policies, refusals, part, has_police_report=bool(case.police_report_id)
        )
        if not approval and needs_approval(policies, refusals, part):
            plan = GateRefusal("Missing evidence: APPROVAL")
        else:
            plan = plan_freeze(
                amount=part,
                policies=rules,
                channels=channels,
                city_now=city_now,
                traces=list(flow.traces),
                account_checked=True,
                statement_id=case.statement_id,
                police_report_id=case.police_report_id,
                approval_id=approval,
                already_requested=already,
                pending_amount=covered,
                traced_left=flow.left,
            )
        if isinstance(plan, GateRefusal):
            await ask_for_missing(services, case, flow.account_id, flow.traces, part, plan)
            if any(refusal.reason == "POLICE_REPORT_REQUIRED" for refusal in refusals):
                await _ask(services, case, "POLICE_REPORT")
            await _decide(services, case, flow, judgement, outcome=f"Not frozen: {plan.reason}")
            continue
        request = _freeze_request(case, flow, plan, policies, refusals, approval)
        if request is None:
            reasons = ", ".join(dict.fromkeys(refusal.reason for refusal in refusals))
            outcome = f"Not frozen: the bank already refused this request ({reasons})"
            await _decide(services, case, flow, judgement, outcome=outcome)
            continue
        await _decide(
            services,
            case,
            flow,
            judgement,
            outcome=plan.reason,
            basis=plan.basis,
            amount=plan.amount,
        )
        await _send_action(services, case, request, Priority.FREEZE)
        if plan.kind == "TEMPORARY" and plan.amount > CONFIRM_WITHOUT_REPORT:
            await _ask(services, case, "POLICE_REPORT")  # It often comes late.
        already = True


def _freeze_request(
    case: Case,
    flow: MoneyFlow,
    plan: FreezePlan,
    policies: list[RulePolicyRow],
    refusals: list[Refusal],
    approval: str | None,
) -> dict | None:
    """The request to send, or None when the bank already refused all we could ask."""
    evidence = list(plan.evidence)
    if any("ACCOUNT_CHECK" in p.required_evidence for p in policies):
        evidence.append(flow.account_id)
    request = {
        "type": "REQUEST_FREEZE",
        "account_id": flow.account_id,
        "amount": plan.amount,
        "basis": plan.basis,
        "evidence": list(dict.fromkeys(evidence)),
    }
    if plan.channel:
        request["channel"] = plan.channel
    held = [flow.account_id, case.statement_id, case.police_report_id, approval]
    return next_request(request, refusals, [item for item in held if item])


async def ask_for_missing(
    services: Services,
    case: Case,
    account_id: str,
    traces: list[str],
    amount: int,
    refusal: GateRefusal,
) -> None:
    """Ask for the evidence that a bank's rule still needs."""
    if "STATEMENT" in refusal.reason and not case.statement_id:
        await _ask(services, case, "HOW_IT_HAPPENED")
    if "POLICE_REPORT" in refusal.reason:
        await _ask(services, case, "POLICE_REPORT")
    if "APPROVAL" in refusal.reason and await may_escalate(services, case.id, account_id, amount):
        await _escalate(services, case, account_id, traces, amount)
        # Money that leaves meanwhile can bring the amount below the limit.
        await _watch(services, case, account_id)


async def _unfrozen_balance(services: Services, case: Case, account_id: str) -> int:
    """What is left to freeze, from the account as we last saw it."""
    async with services.sessions() as session:
        seen = await session.get_one(SeenAccount, (case.run_id, account_id))
    balance = seen.record.get("balance")
    if balance is None:
        return sys.maxsize
    return balance - sum(freeze["amount"] for freeze in active_freezes(seen.record))


def active_freezes(account: dict) -> list[dict]:
    freezes = account.get("freezes") or account.get("own_freezes") or []
    return [f for f in freezes if f.get("status") not in {"LAPSED", "RELEASED"}]


async def _known_transfer(services: Services, case: Case) -> SeenTransfer | None:
    """The bank's record of the theft. A caller's claimed id may not exist."""
    if not case.transfer_ref:
        return None
    async with services.sessions() as session:
        return await session.get(SeenTransfer, (case.run_id, case.transfer_ref))


async def _refresh_trail(services: Services, case: Case) -> None:
    """Look again, because stolen money can leave while a freeze is on its way."""
    seen = await _known_transfer(services, case)
    if seen is None:
        return
    transfer = {
        "ref": seen.ref,
        "at": seen.at.isoformat(),
        "amount": seen.amount,
        "from_account": seen.from_account,
        "to_account": seen.to_account,
        "to_bank": seen.to_bank,
    }
    transfers = await _stolen_transfers(services, case, transfer)
    holdings = await _follow_all(services, case, transfers)
    victims = {item["from_account"] for item in transfers}
    async with services.sessions.begin() as session:
        stored = await session.get_one(Case, case.id)
        stored.amount_stolen = sum(item["amount"] for item in transfers)
        await _save_trail(session, case, victims, holdings)
    await _share_accounts(services, case)


async def _save_trail(
    session: AsyncSession, case: Case, victims: set[str], holdings: dict[str, Holding]
) -> None:
    """Replace what we knew about this case's money with the newest trace."""
    await session.execute(MoneyFlow.__table__.delete().where(MoneyFlow.case_id == case.id))
    session.add_all(
        MoneyFlow(
            run_id=case.run_id,
            case_id=case.id,
            account_id=holding.account_id,
            bank=holding.bank,
            received=holding.received,
            left=holding.left_here,
            arrived_at=holding.arrived_at or datetime.now(UTC),
            traces=holding.traces,
            role="RECEIVER",
            sent_on=[hop.as_record() for hop in holding.outgoing],
        )
        for holding in holdings.values()
        if holding.account_id not in victims
    )


async def _follow(services: Services, case: Case, transfer: dict) -> dict:
    """Trace the money, looking up only the accounts that stolen money reached."""
    city_run = await _city_run(services, case.run_id)
    outgoing: dict[str, list[dict]] = {}
    while True:
        holdings = trace(
            transfer["to_account"],
            transfer["to_bank"],
            transfer["amount"],
            datetime.fromisoformat(transfer["at"]),
            transfer["ref"],
            outgoing,
        )
        unread = [account for account in holdings if account not in outgoing]
        if not unread:
            return holdings
        found = await asyncio.gather(
            *(_account_transfers(services, case.run_id, city_run, account) for account in unread)
        )
        for account, rows in zip(unread, found, strict=True):
            outgoing[account] = sorted(rows, key=lambda t: t["at"])


async def _follow_all(services: Services, case: Case, transfers: list[dict]) -> dict:
    parts = [await _follow(services, case, transfer) for transfer in transfers]
    return merge_holdings(parts)


async def _stolen_transfers(services: Services, case: Case, primary: dict) -> list[dict]:
    from app.engine.missing_transfer import _claims_of, stolen_transfers

    claims = await _claims_of(services, case)
    city_run = await _city_run(services, case.run_id)
    found = await stolen_transfers(services, case.run_id, city_run, claims, primary)
    return found or [primary]


async def _share_accounts(services: Services, case: Case) -> None:
    """Give each case only the stolen money that is still on a shared account."""
    city_run = await _city_run(services, case.run_id)
    async with services.sessions() as session:
        accounts = {
            flow.account_id
            for flow in await session.scalars(select(MoneyFlow).where(MoneyFlow.case_id == case.id))
        }
    for account_id in accounts:
        async with services.sessions() as session:
            flows = list(
                await session.scalars(
                    select(MoneyFlow).where(
                        MoneyFlow.run_id == case.run_id, MoneyFlow.account_id == account_id
                    )
                )
            )
        if len(flows) < 2:
            continue
        outgoing = await _account_transfers(services, case.run_id, city_run, account_id)
        for flow in flows:
            others = [other for other in flows if other.id != flow.id]
            left = share_remaining(
                flow.arrived_at,
                flow.received,
                [(other.arrived_at, other.received) for other in others],
                outgoing,
            )
            async with services.sessions.begin() as session:
                stored = await session.get_one(MoneyFlow, flow.id)
                stored.left = left


async def _open_case(services, event, payload, understanding, transfer) -> Case:
    async with services.sessions() as session:
        existing = await session.scalar(
            select(CaseMessage).where(
                CaseMessage.run_id == event.run_id, CaseMessage.message_id == payload["id"]
            )
        )
        if existing:
            return await session.get_one(Case, existing.case_id)
        if transfer:
            same = await session.scalar(
                select(Case).where(
                    Case.run_id == event.run_id,
                    Case.transfer_ref == transfer["ref"],
                    Case.state != "CLOSED",
                )
            )
            if same:
                city_case = same.city_case_id
                case_id = same.id
            else:
                city_case = None
                case_id = None
        else:
            city_case = None
            case_id = None

    if case_id is None:
        city_case = await services.city.open_case(payload["run_id"], [payload["id"]])
        async with services.sessions.begin() as session:
            case = Case(
                run_id=event.run_id,
                city_case_id=city_case,
                kind="THEFT",
                state="INVESTIGATING",
                caller_bank=payload["bank"],
                customer_id=payload["customer"]["id"],
                customer_name=payload["customer"]["name"],
                customer_accounts=payload["customer"]["accounts"],
                language=reply_language(payload["text"], understanding.language),
                summary=understanding.summary,
                transfer_ref=transfer["ref"] if transfer else None,
                opened_at=event.at,
            )
            session.add(case)
            await session.flush()
            case_id = case.id
    else:
        await services.city.add_message(payload["run_id"], city_case, payload["id"])

    async with services.sessions.begin() as session:
        session.add(
            CaseMessage(
                run_id=event.run_id,
                message_id=payload["id"],
                case_id=case_id,
                at=event.at,
                bank=payload["bank"],
                text=payload["text"],
                transfer_ref=payload.get("transfer_ref"),
                language=understanding.language,
                understanding=understanding.model_dump(mode="json"),
            )
        )
        await give_to_case(session, event.run_id, payload["id"], case_id)
        case = await session.get_one(Case, case_id)
    return case


async def _understand(services: Services, run_id: uuid.UUID, payload: dict):
    message = MessageInput(
        text=payload["text"],
        bank=payload["bank"],
        customer_accounts=payload["customer"]["accounts"],
        transfer_ref=payload.get("transfer_ref"),
        sent_at=datetime.fromisoformat(payload["at"]),
    )
    try:
        answer = services.llm.understand_message(message)
        result = await with_cost(services, answer, run_id=run_id, message_id=payload["id"])
        return result.output
    except LLMUnavailableError:
        return (await FallbackLLMService().understand_message(message)).output


async def _reply_without_case(services: Services, payload: dict, language: str) -> None:
    text = {
        Language.BANGLA: "আপনার বার্তা পেয়েছি। এটি চুরির অভিযোগ হিসেবে দেখা যায়নি।",
        Language.BANGLISH: "Apnar message peyechi. Eta churir ovijog hisebe dekha jayni.",
        Language.ENGLISH: "We received your message. It does not look like a theft report.",
    }.get(language, "We received your message.")
    owner = bool(payload["customer"]["accounts"])
    text = safe_reply(
        text,
        language=language,
        customer_accounts=payload["customer"]["accounts"],
        owner=owner,
    )
    try:
        await services.city.reply(payload["run_id"], payload["id"], text)
    except CityError as error:
        logger.warning("Could not reply to %s: %s", payload["id"], error)


async def _ask(services: Services, case: Case, info: str) -> None:
    async with services.sessions.begin() as session:
        stored = await session.get_one(Case, case.id)
        if info == "HOW_IT_HAPPENED" and stored.asked_how:
            return
        if info == "POLICE_REPORT" and stored.asked_police:
            return
        if info == "HOW_IT_HAPPENED":
            stored.asked_how = True
        if info == "POLICE_REPORT":
            stored.asked_police = True
    await _send_action(services, case, {"type": "ASK_CALLER", "info": info}, Priority.NORMAL)


async def _watch(services: Services, case: Case, account_id: str) -> None:
    watches = await actions_of(services, case.id, "WATCH_ACCOUNT", account_id=account_id)
    if any(watch.status in {"SENT", "DONE", "PENDING"} for watch in watches):
        return
    await _send_action(
        services,
        case,
        {"type": "WATCH_ACCOUNT", "account_id": account_id, "minutes": 20},
        Priority.NORMAL,
    )


async def _escalate(
    services: Services, case: Case, account_id: str, traces: list[str], amount: int
) -> None:
    await _send_action(
        services,
        case,
        {
            "type": "ESCALATE",
            "account_id": account_id,
            "amount": amount,
            "evidence": list(traces),
        },
        Priority.FREEZE,
    )


async def _send_action(services: Services, case: Case, body: dict, priority: Priority) -> None:
    key = str(uuid.uuid4())
    async with services.sessions.begin() as session:
        action = Action(
            run_id=case.run_id,
            case_id=case.id,
            type=body["type"],
            body=body,
            idempotency_key=key,
            status="PENDING",
            created_at=await _city_stamp(services, case.run_id),
        )
        session.add(action)
        await session.flush()
        action_id = action.id
        city_run = (await session.get_one(Run, case.run_id)).city_run_id
        city_case = case.city_case_id
    try:
        answer = await services.city.start_action(
            city_run, city_case, body, idempotency_key=key, priority=priority
        )
    except OutcomeUnknownError:
        async with services.sessions.begin() as session:
            stored = await session.get_one(Action, action_id)
            stored.status = "UNKNOWN"
        return
    except CityError as error:
        async with services.sessions.begin() as session:
            stored = await session.get_one(Action, action_id)
            stored.status = "FAILED"
            stored.result = {"error": error.code, "message": error.message}
        logger.warning("Action %s failed: %s", body["type"], error)
        return
    async with services.sessions.begin() as session:
        stored = await session.get_one(Action, action_id)
        stored.status = "SENT"
        stored.city_action_id = answer.get("action_id")


async def _close(
    services: Services,
    case: Case,
    freezes: list[Freeze],
    flows: list[MoneyFlow],
    at: datetime,
    *,
    outcome: str | None = None,
    note: str = "",
) -> None:
    """`outcome` is calculated from the freezes, unless it was already decided elsewhere."""
    permanent = sum(f.amount for f in freezes if f.kind == "PERMANENT" and f.status == "ACTIVE")
    if case.closed_at:
        await _close_again(services, case, permanent)
        return
    stolen = case.amount_stolen
    if outcome is None:
        innocent = await _receiver_is_innocent(services, case, flows)
        outcome = _theft_outcome(stolen, permanent, innocent)
    language = case.language if case.language in set(Language) else Language.ENGLISH
    owner = bool(case.customer_accounts)
    if outcome in CALLER_NOTES:
        caller_facts = [CALLER_NOTES[outcome]]
        bank_facts = [note, case.summary]
    else:
        caller_facts = [
            f"Outcome: {outcome}",
            f"Frozen: {permanent} Tk. The money is held at the bank and has not been returned.",
        ]
        bank_facts = [
            f"Stolen {stolen} Tk.",
            f"Permanently frozen {permanent} Tk.",
            note,
            case.summary,
        ]
    closing = ClosingInput(
        language=language,
        outcome=outcome,
        caller_facts=caller_facts,
        bank_facts=[fact for fact in bank_facts if fact],
        next_steps=NEXT_STEPS.get(outcome, []),
    )
    try:
        answer = services.llm.write_closing(closing)
        texts = (await with_cost(services, answer, run_id=case.run_id, case_id=case.id)).output
    except LLMUnavailableError:
        # The stand-in can't translate next steps. Its own text sends the caller to the bank.
        closing = closing.model_copy(update={"next_steps": []})
        texts = (await FallbackLLMService().write_closing(closing)).output
    evidence = [case.transfer_ref] if case.transfer_ref else []
    evidence.extend(f.city_freeze_id for f in freezes)
    caller_message = safe_reply(
        texts.message_to_caller,
        language=language,
        customer_accounts=list(case.customer_accounts or []),
        owner=owner,
    )
    body = {
        "outcome": outcome,
        "message_to_caller": caller_message,
        "report_to_bank": texts.report_to_bank,
        "evidence": evidence,
    }
    if not await _close_in_city(services, case, body, at):
        return
    async with services.sessions.begin() as session:
        stored = await session.get_one(Case, case.id)
        stored.state = "CLOSED"
        stored.outcome = outcome
        clock = city_clock(await session.get_one(Run, case.run_id))
        stored.closed_at = clock.now(datetime.now(UTC)) if clock else at
        stored.amount_frozen = permanent
        stored.message_to_caller = caller_message
        stored.report_to_bank = texts.report_to_bank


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


def _theft_outcome(stolen: int, permanent: int, receiver_is_innocent: bool) -> str:
    if not stolen:
        return "REJECTED"
    if permanent >= stolen:
        return "RECOVERED"
    if permanent:
        return "PARTIAL"
    return "REJECTED" if receiver_is_innocent else "LOST"


async def _receiver_is_innocent(services: Services, case: Case, flows: list[MoneyFlow]) -> bool:
    """Did the caller pay an honest account that still holds the money? Then it was no theft.

    An honest account further along the trail doesn't count: a thief may have paid it.
    """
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


async def _decide(
    services: Services,
    case: Case,
    flow: MoneyFlow,
    judgement: Judgement,
    *,
    outcome: str | None = None,
    basis: str | None = None,
    amount: int | None = None,
) -> None:
    """Record the judgement and what we did about it, unless nothing changed since last time."""
    reason = f"{outcome}. {judgement.reason}" if outcome else judgement.reason
    async with services.sessions.begin() as session:
        latest = await session.scalar(
            select(Decision)
            .where(Decision.case_id == case.id, Decision.account_id == flow.account_id)
            .order_by(Decision.at.desc())
            .limit(1)
        )
        if latest and (
            latest.verdict,
            latest.reason,
            latest.innocent_explanation,
            latest.amount,
        ) == (judgement.verdict, reason, judgement.innocent_explanation, amount):
            return
        session.add(
            Decision(
                run_id=case.run_id,
                case_id=case.id,
                at=datetime.now(UTC),
                type="FREEZE",
                verdict=judgement.verdict,
                reason=reason,
                innocent_explanation=judgement.innocent_explanation,
                account_id=flow.account_id,
                amount=amount,
                basis=basis,
                evidence=list(dict.fromkeys([*flow.traces, *judgement.evidence_ids])),
                signals=[s.model_dump(mode="json") for s in judgement.signals],
                unsure=judgement.unsure,
                decided_by=judgement.decided_by,
                corrections_used=judgement.correction_ids,
            )
        )


async def _note(services, case, at, kind, title) -> None:
    async with services.sessions.begin() as session:
        seq = await session.scalar(select(func.count()).where(Timeline.case_id == case.id))
        session.add(
            Timeline(
                run_id=case.run_id,
                case_id=case.id,
                seq=(seq or 0) + 1,
                at=at,
                type=kind,
                title=title,
                status="DONE",
            )
        )


async def _transfer(services, run_id, city_run, ref) -> dict | None:
    try:
        record = await services.city.transfer(city_run, ref)
    except CityError as error:
        if error.code == "TRANSFER_NOT_FOUND":
            return None
        raise
    async with services.sessions.begin() as session:
        await session.merge(
            SeenTransfer(
                run_id=run_id,
                ref=record["ref"],
                at=datetime.fromisoformat(record["at"]),
                amount=record["amount"],
                from_account=record["from_account"],
                from_bank=record["from_bank"],
                to_account=record["to_account"],
                to_bank=record["to_bank"],
                memo=record.get("memo") or "",
                seen_at=datetime.now(UTC),
            )
        )
    return record


async def _account(services, run_id, city_run, account_id) -> dict:
    record = await services.city.account(city_run, account_id)
    async with services.sessions.begin() as session:
        await session.merge(
            SeenAccount(
                run_id=run_id,
                account_id=account_id,
                bank=record["bank"],
                view=record["view"],
                looked_up_at=datetime.now(UTC),
                record=record,
            )
        )
    return record


async def _account_transfers(services, run_id, city_run, account_id) -> list[dict]:
    return await services.city.account_transfers(city_run, account_id)


async def _city_run(services, run_id) -> str:
    async with services.sessions() as session:
        return (await session.get_one(Run, run_id)).city_run_id


async def _city_stamp(services, run_id) -> datetime:
    async with services.sessions() as session:
        run = await session.get_one(Run, run_id)
    clock = city_clock(run)
    return clock.now(datetime.now(UTC)) if clock else datetime.now(UTC)


async def _covered_amount(services, case_id, account_id) -> int:
    """Money already frozen, or in a freeze request that may still succeed."""
    requests = await actions_of(services, case_id, "REQUEST_FREEZE", account_id=account_id)
    async with services.sessions() as session:
        lapsed = set(
            await session.scalars(
                select(Freeze.city_freeze_id).where(
                    Freeze.case_id == case_id, Freeze.status == "LAPSED"
                )
            )
        )
    accepted = {  # By freeze, because a renewal is a second request for the same one.
        request.result["freeze_id"]: request.body["amount"]
        for request in requests
        if answer_status(request) == "ACCEPTED" and request.result["freeze_id"] not in lapsed
    }
    return sum(accepted.values()) + sum(r.body["amount"] for r in requests if is_open(r))


async def _confirm_ready_freezes(services, case, freezes, city_now) -> None:
    for freeze in freezes:
        if freeze.kind != "TEMPORARY" or freeze.status != "ACTIVE":
            continue
        confirmations = await actions_of(
            services, case.id, "CONFIRM_FREEZE", freeze_id=freeze.city_freeze_id
        )
        if any(action.status in {"SENT", "DONE", "PENDING"} for action in confirmations):
            continue
        policies = await policies_for(services, case.run_id, freeze.bank)
        confirm = next((p for p in policies if p.action == "CONFIRM"), None)
        evidence = list(freeze.evidence)
        if case.police_report_id and case.police_report_id not in evidence:
            evidence.append(case.police_report_id)
        if freeze.amount > CONFIRM_WITHOUT_REPORT and not case.police_report_id:
            await _ask(services, case, "POLICE_REPORT")
            if freeze.expires_at and city_now >= freeze.expires_at - RENEW_BEFORE:
                await _renew(services, case, freeze)
            continue
        await _send_action(
            services,
            case,
            {
                "type": "CONFIRM_FREEZE",
                "freeze_id": freeze.city_freeze_id,
                "basis": confirm.basis if confirm else freeze.basis,
                "evidence": evidence,
            },
            Priority.FREEZE,
        )


async def _renew(services: Services, case: Case, freeze: Freeze) -> None:
    """The same request again extends a temporary freeze."""
    request = {
        "type": "REQUEST_FREEZE",
        "account_id": freeze.account_id,
        "amount": freeze.amount,
        "basis": freeze.basis,
        "evidence": list(freeze.evidence),
    }
    earlier = await actions_of(services, case.id, "REQUEST_FREEZE", account_id=freeze.account_id)
    if any(is_open(action) for action in earlier):
        return
    refusals = await refusals_of(services, case.id, "REQUEST_FREEZE", account_id=freeze.account_id)
    if next_request(request, refusals, []) == request:
        await _send_action(services, case, request, Priority.FREEZE)


async def _has_open_freeze_work(services, case_id) -> bool:
    async with services.sessions() as session:
        pending = await session.scalar(
            select(func.count()).where(
                Action.case_id == case_id,
                Action.type.in_(["REQUEST_FREEZE", "ASK_CALLER", "ESCALATE", "WATCH_ACCOUNT"]),
                Action.status.in_(["SENT", "PENDING", "UNKNOWN"]),
            )
        )
    return bool(pending)
