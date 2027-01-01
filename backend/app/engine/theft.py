"""Handles a theft report: open a case, trace the money, freeze what the rules allow."""

import asyncio
import logging
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select

from app.city.errors import CityError, OutcomeUnknownError
from app.city.rate_limit import Priority
from app.db.models import (
    Action,
    Case,
    CaseMessage,
    Decision,
    Freeze,
    MoneyFlow,
    Run,
    SeenAccount,
    SeenTransfer,
    Timeline,
)
from app.engine.clock import city_clock
from app.engine.files import read_attachments
from app.engine.handlers import Services
from app.engine.judgement import Judgement, judge_account
from app.engine.privacy import safe_reply
from app.engine.questions import answer_from_documents
from app.engine.triage import looks_like_question, looks_like_release, reply_language
from app.investigate.ledger import trace
from app.investigate.signals import AccountFacts
from app.llm.contract import (
    ClosingInput,
    Intent,
    Language,
    LLMUnavailableError,
    MessageInput,
    StoryType,
    Verdict,
)
from app.llm.fallback import FallbackLLMService
from app.rules.gate import GateRefusal, plan_confirm, plan_freeze, split_amounts
from app.rules.load import channels_for, policies_for

logger = logging.getLogger(__name__)

THEFT_STORIES = {
    StoryType.UNAUTHORISED,
    StoryType.TRICKED,
    StoryType.CODE_SHARED,
}


async def handle_message(services: Services, event) -> None:
    payload = event.payload
    understanding = await _understand(services, payload)
    transfer = None
    if payload.get("transfer_ref"):
        transfer = await _transfer(
            services, event.run_id, payload["run_id"], payload["transfer_ref"]
        )

    owner_accounts = set(payload["customer"]["accounts"])
    left_caller = bool(transfer and transfer["from_account"] in owner_accounts)
    theft = left_caller or understanding.intent == Intent.THEFT_REPORT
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
        await _ask(services, case, "TRANSACTION_ID")
        return
    await _investigate(services, case, transfer, event.at)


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
        if action.type == "ASK_CALLER" and result.get("status") == "AVAILABLE":
            if result.get("evidence_id"):
                if action.body.get("info") == "POLICE_REPORT":
                    files = result.get("attachments") or []
                    case.police_report_id = files[0]["id"] if files else result["evidence_id"]
                    police_files = files
                else:
                    case.statement_id = result["evidence_id"]
                    police_files = []
        else:
            police_files = []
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
                freeze.expires_at = None
                freeze.basis = action.body.get("basis") or freeze.basis
                freeze.evidence = action.body.get("evidence") or freeze.evidence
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
            expires = None
            if result.get("kind") == "TEMPORARY":
                expires = event.at + timedelta(minutes=30)
            session.add(
                Freeze(
                    run_id=event.run_id,
                    case_id=case.id,
                    city_freeze_id=result["freeze_id"],
                    account_id=action.body["account_id"],
                    bank=action.body.get("bank") or _bank_of(action.body["account_id"]),
                    amount=action.body["amount"],
                    basis=action.body["basis"],
                    kind=result.get("kind") or "PERMANENT",
                    status="ACTIVE",
                    expires_at=expires,
                    evidence=action.body.get("evidence") or [],
                )
            )
            case.amount_frozen += action.body["amount"]
        case_id = case.id
        city_run_id = event.payload["run_id"]
    if police_files:
        readings = await read_attachments(
            services, event.run_id, city_run_id, case_id, police_files
        )
        if readings and not readings[0].matches_records:
            async with services.sessions.begin() as session:
                stored = await session.get_one(Case, case_id)
                stored.police_report_id = None
    if listed:
        from app.engine.recover import apply_request_list

        await apply_request_list(services, case_id, result.get("requests") or [])
    await _continue(services, case_id, event.at)


async def handle_caller_update(services: Services, event) -> None:
    payload = event.payload
    async with services.sessions.begin() as session:
        link = await session.get(CaseMessage, (event.run_id, payload["message_id"]))
        if link is None:
            return
        case = await session.get_one(Case, link.case_id)
        if payload.get("info") == "POLICE_REPORT":
            files = payload.get("attachments") or []
            case.police_report_id = files[0]["id"] if files else payload.get("evidence_id")
        elif payload.get("evidence_id"):
            case.statement_id = payload["evidence_id"]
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
    holdings = await _follow(services, case, transfer)
    async with services.sessions.begin() as session:
        stored = await session.get_one(Case, case.id)
        stored.amount_stolen = transfer["amount"]
        stored.transfer_ref = transfer["ref"]
        stored.state = "INVESTIGATING"
        await session.execute(MoneyFlow.__table__.delete().where(MoneyFlow.case_id == case.id))
        for holding in holdings.values():
            if holding.account_id == transfer["from_account"]:
                continue
            session.add(
                MoneyFlow(
                    run_id=case.run_id,
                    case_id=case.id,
                    account_id=holding.account_id,
                    bank=holding.bank,
                    received=holding.received,
                    left=holding.left_here,
                    arrived_at=holding.arrived_at or at,
                    traces=holding.traces,
                    role="RECEIVER",
                )
            )
    if not case.asked_how:
        await _ask(services, case, "HOW_IT_HAPPENED")
    await _continue(services, case.id, at)


async def continue_case(
    services: Services,
    case_id: uuid.UUID,
    at: datetime,
    *,
    closing: bool = False,
    notify_city: bool = True,
) -> None:
    await _continue(services, case_id, at, closing=closing, notify_city=notify_city)


async def _continue(
    services: Services,
    case_id: uuid.UUID,
    at: datetime,
    *,
    closing: bool = False,
    notify_city: bool = True,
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

        await resume_release(
            services, release_case, at, closing=closing, notify_city=notify_city
        )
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
        await _act_on(services, case, flow, judgement, city_now)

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
    await _confirm_ready_freezes(services, case, freezes, city_now)
    async with services.sessions() as session:
        case = await session.get_one(Case, case_id)
        run = await session.get_one(Run, case.run_id)
        freezes = list(await session.scalars(select(Freeze).where(Freeze.case_id == case_id)))
        pending = await session.scalar(
            select(func.count()).where(
                Action.case_id == case_id,
                Action.status.in_(["SENT", "UNKNOWN", "PENDING"]),
                Action.type.in_(["REQUEST_FREEZE", "CONFIRM_FREEZE", "RELEASE_FREEZE", "ESCALATE"]),
            )
        )
    temporary = any(f.kind == "TEMPORARY" and f.status == "ACTIVE" for f in freezes)
    under_review = any(f.status == "UNDER_REVIEW" for f in freezes)
    frozen_on = {}
    for freeze in freezes:
        if freeze.status == "ACTIVE":
            frozen_on[freeze.account_id] = frozen_on.get(freeze.account_id, 0) + freeze.amount
    moving = any(flow.left > frozen_on.get(flow.account_id, 0) for flow in flows)
    closing_window = bool(run.ends_at and city_now >= run.ends_at - timedelta(minutes=5))
    if pending and notify_city and run.status != "ENDED":
        return
    if (temporary or under_review) and not closing:
        return
    if moving and not closing_window and not closing:
        return
    await _close(services, case, freezes, flows, at, notify_city=notify_city)


async def _judge(services: Services, case: Case, flow: MoneyFlow) -> tuple[MoneyFlow, Judgement]:
    account = await _account(
        services, case.run_id, await _city_run(services, case.run_id), flow.account_id
    )
    transfers = await _account_transfers(
        services, case.run_id, await _city_run(services, case.run_id), flow.account_id
    )
    facts = AccountFacts(
        account_id=flow.account_id,
        account_type=account.get("type") or "",
        view=account.get("view") or "FULL",
        monthly=account.get("monthly") or [],
        transfers=transfers,
        stolen_received=flow.received,
        arrived_at=flow.arrived_at,
        phone=account.get("phone"),
        sim_changed=account.get("sim_changed"),
        opened=account.get("opened"),
    )
    return flow, await judge_account(services, case, flow, facts)


async def _act_on(
    services: Services, case: Case, flow: MoneyFlow, judgement: Judgement, city_now: datetime
) -> None:
    """Freeze the traced money if the judgement and the bank's rules allow it."""
    if not judgement.freeze:
        if judgement.verdict is Verdict.UNCLEAR:
            await _watch(services, case, flow.account_id)
        await _decide(services, case, flow, judgement)
        return

    policies = await policies_for(services, case.run_id, flow.bank)
    channels = await channels_for(services, case.run_id, flow.bank)
    covered = await _covered_amount(services, case.id, flow.account_id)
    remaining = max(flow.left - covered, 0)
    if remaining <= 0:
        return
    already = covered > 0
    parts = split_amounts(remaining, policies)
    for part in parts:
        plan = plan_freeze(
            amount=part,
            policies=policies,
            channels=channels,
            city_now=city_now,
            traces=list(flow.traces),
            account_checked=True,
            statement_id=case.statement_id,
            police_report_id=case.police_report_id,
            approval_id=None,
            already_requested=already,
            pending_amount=covered,
            traced_left=flow.left,
        )
        if isinstance(plan, GateRefusal):
            if "STATEMENT" in plan.reason and not case.statement_id:
                await _ask(services, case, "HOW_IT_HAPPENED")
            if "POLICE_REPORT" in plan.reason and not case.asked_police:
                await _ask(services, case, "POLICE_REPORT")
            if "APPROVAL" in plan.reason:
                await _escalate(services, case, flow, part)
            await _decide(services, case, flow, judgement, outcome=f"Not frozen: {plan.reason}")
            continue
        evidence = list(plan.evidence)
        if any("ACCOUNT_CHECK" in p.required_evidence for p in policies):
            if flow.account_id not in evidence:
                evidence.append(flow.account_id)
        body = {
            "type": "REQUEST_FREEZE",
            "account_id": flow.account_id,
            "amount": plan.amount,
            "basis": plan.basis,
            "evidence": evidence,
        }
        if plan.channel:
            body["channel"] = plan.channel
        await _decide(
            services,
            case,
            flow,
            judgement,
            outcome=plan.reason,
            basis=plan.basis,
            amount=plan.amount,
        )
        await _send_action(services, case, body, Priority.FREEZE)
        already = True


async def _refresh_trail(services: Services, case: Case) -> None:
    """Look again, because stolen money can leave while a freeze is on its way."""
    if not case.transfer_ref:
        return
    async with services.sessions() as session:
        seen = await session.get(SeenTransfer, (case.run_id, case.transfer_ref))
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
    holdings = await _follow(services, case, transfer)
    async with services.sessions.begin() as session:
        await session.execute(MoneyFlow.__table__.delete().where(MoneyFlow.case_id == case.id))
        for holding in holdings.values():
            if holding.account_id == transfer["from_account"]:
                continue
            session.add(
                MoneyFlow(
                    run_id=case.run_id,
                    case_id=case.id,
                    account_id=holding.account_id,
                    bank=holding.bank,
                    received=holding.received,
                    left=holding.left_here,
                    arrived_at=holding.arrived_at or seen.at,
                    traces=holding.traces,
                    role="RECEIVER",
                )
            )


async def _follow(services: Services, case: Case, transfer: dict) -> dict:
    city_run = await _city_run(services, case.run_id)
    outgoing: dict[str, list[dict]] = {}
    frontier = [transfer["to_account"]]
    seen = set()
    while frontier:
        account = frontier.pop(0)
        if account in seen or account in {"CASH", "UNKNOWN"}:
            continue
        seen.add(account)
        rows = await _account_transfers(services, case.run_id, city_run, account)
        outgoing[account] = sorted(rows, key=lambda t: t["at"])
        for row in rows:
            other = row.get("other")
            if row["dir"] == "OUT" and other and other not in seen:
                frontier.append(other)
    return trace(
        transfer["to_account"],
        transfer["to_bank"],
        transfer["amount"],
        datetime.fromisoformat(transfer["at"]),
        transfer["ref"],
        outgoing,
    )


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
                transfer_ref=transfer["ref"] if transfer else payload.get("transfer_ref"),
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
        case = await session.get_one(Case, case_id)
    return case


async def _understand(services: Services, payload: dict):
    message = MessageInput(
        text=payload["text"],
        bank=payload["bank"],
        customer_accounts=payload["customer"]["accounts"],
        transfer_ref=payload.get("transfer_ref"),
        sent_at=datetime.fromisoformat(payload["at"]),
    )
    try:
        return (await services.llm.understand_message(message)).output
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
    async with services.sessions() as session:
        existing = await session.scalar(
            select(Action).where(
                Action.case_id == case.id,
                Action.type == "WATCH_ACCOUNT",
                Action.status.in_(["SENT", "DONE", "PENDING"]),
            )
        )
        if existing and existing.body.get("account_id") == account_id:
            return
    await _send_action(
        services,
        case,
        {"type": "WATCH_ACCOUNT", "account_id": account_id, "minutes": 20},
        Priority.NORMAL,
    )


async def _escalate(services: Services, case: Case, flow: MoneyFlow, amount: int) -> None:
    await _send_action(
        services,
        case,
        {
            "type": "ESCALATE",
            "account_id": flow.account_id,
            "amount": amount,
            "evidence": list(flow.traces),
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
            created_at=datetime.now(UTC),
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
    notify_city: bool = True,
) -> None:
    permanent = sum(f.amount for f in freezes if f.kind == "PERMANENT" and f.status == "ACTIVE")
    stolen = case.amount_stolen
    if case.kind == "RELEASE_REQUEST":
        released = any(f.status == "RELEASED" for f in freezes)
        outcome = "RELEASED" if released else "RELEASE_REFUSED"
    elif stolen and permanent >= stolen:
        outcome = "RECOVERED"
    elif permanent:
        outcome = "PARTIAL"
    elif stolen:
        outcome = "LOST"
    else:
        outcome = "REJECTED"
    language = case.language if case.language in set(Language) else Language.ENGLISH
    owner = bool(case.customer_accounts)
    try:
        texts = (
            await services.llm.write_closing(
                ClosingInput(
                    language=language,
                    outcome=outcome,
                    caller_facts=[f"Outcome: {outcome}", f"Frozen: {permanent} Tk"],
                    bank_facts=[
                        f"Stolen {stolen} Tk.",
                        f"Permanently frozen {permanent} Tk.",
                        case.summary,
                    ],
                )
            )
        ).output
    except LLMUnavailableError:
        texts = (
            await FallbackLLMService().write_closing(
                ClosingInput(
                    language=Language.ENGLISH,
                    outcome=outcome,
                    caller_facts=[outcome],
                    bank_facts=[f"Stolen {stolen} Tk, frozen {permanent} Tk."],
                )
            )
        ).output
    evidence = [case.transfer_ref] if case.transfer_ref else []
    evidence.extend(f.city_freeze_id for f in freezes)
    caller_message = safe_reply(
        texts.message_to_caller,
        language=language,
        customer_accounts=list(case.customer_accounts or []),
        owner=owner,
    )
    if notify_city:
        city_run = await _city_run(services, case.run_id)
        try:
            await services.city.close_case(
                city_run,
                case.city_case_id,
                {
                    "outcome": outcome,
                    "message_to_caller": caller_message,
                    "report_to_bank": texts.report_to_bank,
                    "evidence": evidence,
                },
            )
        except CityError as error:
            if error.code not in {"RUN_FINISHED", "CASE_CLOSED"}:
                logger.warning("Could not close %s: %s", case.city_case_id, error)
                return
            logger.warning("City would not close %s: %s", case.city_case_id, error)
    async with services.sessions.begin() as session:
        stored = await session.get_one(Case, case.id)
        stored.state = "CLOSED"
        stored.outcome = outcome
        stored.closed_at = at
        stored.amount_frozen = permanent
        stored.message_to_caller = caller_message
        stored.report_to_bank = texts.report_to_bank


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
        if latest and (latest.verdict, latest.reason, latest.amount) == (
            judgement.verdict,
            reason,
            amount,
        ):
            return
        session.add(
            Decision(
                run_id=case.run_id,
                case_id=case.id,
                at=datetime.now(UTC),
                type="FREEZE",
                verdict=judgement.verdict,
                reason=reason,
                account_id=flow.account_id,
                amount=amount,
                basis=basis,
                evidence=list(dict.fromkeys([*flow.traces, *judgement.evidence_ids])),
                signals=[s.model_dump(mode="json") for s in judgement.signals],
                unsure=judgement.unsure,
                decided_by=judgement.decided_by,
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


async def _covered_amount(services, case_id, account_id) -> int:
    """Money already frozen, or in a freeze request that may still succeed."""
    async with services.sessions() as session:
        rows = (
            await session.scalars(
                select(Action).where(Action.case_id == case_id, Action.type == "REQUEST_FREEZE")
            )
        ).all()
    total = 0
    for row in rows:
        if row.body.get("account_id") != account_id:
            continue
        if row.status in {"SENT", "UNKNOWN", "PENDING"}:
            total += int(row.body.get("amount") or 0)
        elif row.status == "DONE" and (row.result or {}).get("status") == "ACCEPTED":
            total += int(row.body.get("amount") or 0)
    return total


async def _confirm_ready_freezes(services, case, freezes, city_now) -> None:
    async with services.sessions() as session:
        case = await session.get_one(Case, case.id)
    for freeze in freezes:
        if freeze.status == "UNDER_REVIEW":
            await _confirm_under_review(services, case, freeze)
            continue
        if freeze.kind != "TEMPORARY" or freeze.status != "ACTIVE":
            continue
        if await _confirm_already_sent(services, case.id, freeze.city_freeze_id):
            continue
        policies = await policies_for(
            services, case.run_id, freeze.bank or _bank_of(freeze.account_id) or case.caller_bank
        )
        confirm = next((p for p in policies if p.action == "CONFIRM"), None)
        evidence = list(freeze.evidence)
        if case.police_report_id and case.police_report_id not in evidence:
            evidence.append(case.police_report_id)
        if freeze.amount > 25000 and not case.police_report_id:
            if not case.asked_police:
                await _ask(services, case, "POLICE_REPORT")
            if freeze.expires_at and city_now >= freeze.expires_at - timedelta(minutes=10):
                await _send_action(
                    services,
                    case,
                    {
                        "type": "REQUEST_FREEZE",
                        "account_id": freeze.account_id,
                        "amount": freeze.amount,
                        "basis": freeze.basis,
                        "evidence": evidence,
                    },
                    Priority.FREEZE,
                )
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


async def _confirm_under_review(services, case: Case, freeze: Freeze) -> None:
    """A rule change put this freeze under review. Confirm it under the rule now in force."""
    bank = freeze.bank or _bank_of(freeze.account_id) or case.caller_bank
    policies = await policies_for(services, case.run_id, bank)
    traces = [item for item in freeze.evidence if str(item).startswith("TX-")]
    plan = plan_confirm(
        amount=freeze.amount,
        policies=policies,
        traces=traces,
        account_id=freeze.account_id,
        account_checked=True,
        statement_id=case.statement_id,
        police_report_id=case.police_report_id,
        approval_id=None,
    )
    if isinstance(plan, GateRefusal):
        if "STATEMENT" in plan.reason and not case.statement_id:
            await _ask(services, case, "HOW_IT_HAPPENED")
        if "POLICE_REPORT" in plan.reason and not case.asked_police:
            await _ask(services, case, "POLICE_REPORT")
        logger.warning(
            "Could not confirm freeze %s under the new rule: %s",
            freeze.city_freeze_id,
            plan.reason,
        )
        return
    if await _confirm_already_sent(services, case.id, freeze.city_freeze_id, basis=plan.basis):
        return
    await _send_action(
        services,
        case,
        {
            "type": "CONFIRM_FREEZE",
            "freeze_id": freeze.city_freeze_id,
            "basis": plan.basis,
            "evidence": plan.evidence,
        },
        Priority.FREEZE,
    )


async def _confirm_already_sent(
    services, case_id, freeze_id: str, *, basis: str | None = None
) -> bool:
    async with services.sessions() as session:
        rows = (
            await session.scalars(
                select(Action).where(
                    Action.case_id == case_id,
                    Action.type == "CONFIRM_FREEZE",
                    Action.status.in_(["SENT", "DONE", "PENDING", "UNKNOWN"]),
                )
            )
        ).all()
    for row in rows:
        if row.body.get("freeze_id") != freeze_id:
            continue
        if basis and row.body.get("basis") != basis:
            continue
        if row.status == "DONE" and (row.result or {}).get("status") != "ACCEPTED":
            continue
        return True
    return False


def _bank_of(account_id: str | None) -> str:
    if not account_id:
        return ""
    return {"BC": "BCB", "DW": "DOEL", "NB": "NEON", "OH": "OHB", "SK": "SKY"}.get(
        account_id[:2], ""
    )


async def handle_rule_change(services: Services, event) -> None:
    from app.rules.load import load_run_documents

    run_city = await _city_run(services, event.run_id)
    await load_run_documents(services, event.run_id, run_city)
    for freeze_id in event.payload.get("freezes_under_review") or []:
        async with services.sessions.begin() as session:
            freeze = await session.scalar(
                select(Freeze).where(
                    Freeze.run_id == event.run_id, Freeze.city_freeze_id == freeze_id
                )
            )
            if freeze is None:
                continue
            freeze.status = "UNDER_REVIEW"
            case = await session.get_one(Case, freeze.case_id)
            if case.state == "CLOSED":
                case.state = "MONITORING"
            case_id = case.id
        await _continue(services, case_id, event.at)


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
