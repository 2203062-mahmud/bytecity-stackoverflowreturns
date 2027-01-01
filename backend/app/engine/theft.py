"""Works on a theft case: trace the money, freeze what the rules allow, and close honestly."""

import asyncio
import uuid
from dataclasses import replace
from datetime import datetime, timedelta

from sqlalchemy import func, select

from app.db.models import Action, Case, Freeze, MoneyFlow, Run, Timeline
from app.engine.clock import CLOSING_WINDOW
from app.engine.closing import close_case
from app.engine.files import adopt_police_report
from app.engine.freezing import act_on, confirm_ready_freezes, covered_amount
from app.engine.handlers import Services
from app.engine.judgement import Judgement, account_facts, judge_account
from app.engine.lookups import city_run_of, city_time, look_up_account, look_up_transfers
from app.engine.model_costs import working_on
from app.engine.sending import ask
from app.engine.theft_evidence import case_signals
from app.engine.trail import refresh_trail, stolen_transfers
from app.llm.contract import Signal

OPEN_STATUSES = ["SENT", "UNKNOWN", "PENDING"]
MONEY_ACTIONS = ["REQUEST_FREEZE", "CONFIRM_FREEZE", "RELEASE_FREEZE"]
# A bank's answer can still arrive in the closing window. After this, the case must close.
LAST_CHANCE = timedelta(minutes=2)


async def investigate(
    services: Services, case: Case, transfer: dict, at: datetime, parts: list[dict] | None = None
) -> None:
    """We know which transfer was stolen, so start to follow the money.

    `parts` are the other transfers of the same theft, when the caller has confirmed them.
    """
    from app.engine.missing_transfer import other_parts

    if parts is None:
        parts = await other_parts(services, case, transfer)
    async with services.sessions.begin() as session:
        stored = await session.get_one(Case, case.id)
        stored.transfer_ref = transfer["ref"]
        stored.more_transfers = [part["ref"] for part in parts]
        stored.amount_stolen = transfer["amount"] + sum(part["amount"] for part in parts)
        stored.state = "INVESTIGATING"
    await adopt_police_report(services, case.id)
    await ask(services, case, "HOW_IT_HAPPENED")
    await continue_case(services, case.id, at)


async def continue_case(
    services: Services, case_id: uuid.UUID, at: datetime, *, closing: bool = False
) -> None:
    """Take the next step. Safe to call at any time, because it starts from the stored facts."""
    async with services.sessions() as session:
        case = await session.get_one(Case, case_id)
        run = await session.get_one(Run, case.run_id)
    if case.state == "CLOSED" or (run.status == "ENDED" and not closing):
        return
    with working_on(case_id=case.id):
        await _take_next_step(services, case, run, at, closing=closing)


async def _take_next_step(
    services: Services, case: Case, run: Run, at: datetime, *, closing: bool
) -> None:
    if case.kind == "RELEASE_REQUEST":
        from app.engine.release import resume_release

        await resume_release(services, case, at, closing=closing)
        return
    if not (await _flows(services, case.id) or await stolen_transfers(services, case)):
        from app.engine.missing_transfer import identify_theft

        await identify_theft(services, case, at, closing=closing)
        return

    await refresh_trail(services, case)
    await _freeze_what_is_at_risk(services, case)
    await _confirm_freezes(services, case, closing=closing)
    waiting = await _still_waiting(services, case, run, at, closing=closing)
    if waiting is not None:
        await close_case(services, case, at, note=waiting)


async def _freeze_what_is_at_risk(services: Services, case: Case) -> None:
    """Judge only accounts with money that is not frozen yet, or the record could contradict a
    freeze. They are judged at the same time, so a clear one never waits for the models.
    """
    flows = await _flows(services, case.id)
    picture = await case_signals(services, case, flows)
    at_risk = [
        flow
        for flow in flows
        if flow.left > await covered_amount(services, case.id, flow.account_id)
    ]
    judgings = [_judge(services, case, flow, picture) for flow in at_risk]
    for judging in asyncio.as_completed(judgings):
        flow, judgement = await judging
        now = await city_time(services, case.run_id)
        await act_on(services, case, flow, judgement, now)


async def _judge(
    services: Services, case: Case, flow: MoneyFlow, picture: list[Signal]
) -> tuple[MoneyFlow, Judgement]:
    city_run = await city_run_of(services, case.run_id)
    account = await look_up_account(services, case.run_id, city_run, flow.account_id)
    transfers = await look_up_transfers(services, case.run_id, city_run, flow.account_id)
    facts = account_facts(account, transfers, flow.received, flow.arrived_at)
    parts = {case.transfer_ref, *case.more_transfers} if case.more_transfers else set()
    facts = replace(facts, got_one_of_several_parts=not parts.isdisjoint(flow.traces))
    return flow, await judge_account(services, case, flow, facts, picture)


async def _confirm_freezes(services: Services, case: Case, *, closing: bool) -> None:
    from app.engine.rule_change import confirm_reviewed_freezes

    freezes = await freezes_of(services, case.id)
    now = await city_time(services, case.run_id)
    # A renewal this late would only hold up the closing.
    await confirm_ready_freezes(services, case, freezes, now, renew=not closing)
    await confirm_reviewed_freezes(services, case, freezes)


async def _still_waiting(
    services: Services, case: Case, run: Run, at: datetime, *, closing: bool
) -> str | None:
    """None while something can still change. Otherwise what the closing report must add."""
    now = max(at, await city_time(services, case.run_id))
    open_money = await _open_amount(services, case.id, MONEY_ACTIONS)
    if closing:
        if open_money and run.ends_at and now < run.ends_at - LAST_CHANCE:
            return None
        return f"A bank had not answered our last request ({open_money} Tk)." if open_money else ""

    freezes = await freezes_of(services, case.id)
    unsettled = any(
        f.status == "UNDER_REVIEW" or (f.kind == "TEMPORARY" and f.status == "ACTIVE")
        for f in freezes
    )
    if open_money or unsettled or await _open_amount(services, case.id, ["ESCALATE"]):
        return None
    frozen: dict[str, int] = {}
    for freeze in freezes:
        if freeze.status == "ACTIVE":
            frozen[freeze.account_id] = frozen.get(freeze.account_id, 0) + freeze.amount
    flows = await _flows(services, case.id)
    could_move = any(flow.left > frozen.get(flow.account_id, 0) for flow in flows)
    if could_move and not (run.ends_at and now >= run.ends_at - CLOSING_WINDOW):
        return None
    return ""


async def _open_amount(services: Services, case_id: uuid.UUID, kinds: list[str]) -> int:
    """The money in requests that a bank hasn't answered. At least 1 when there is a request."""
    async with services.sessions() as session:
        actions = list(
            await session.scalars(
                select(Action).where(
                    Action.case_id == case_id,
                    Action.status.in_(OPEN_STATUSES),
                    Action.type.in_(kinds),
                )
            )
        )
        amounts = {f.city_freeze_id: f.amount for f in await freezes_of(services, case_id)}
    return sum(a.body.get("amount") or amounts.get(a.body.get("freeze_id"), 1) for a in actions)


async def _flows(services: Services, case_id: uuid.UUID) -> list[MoneyFlow]:
    async with services.sessions() as session:
        return list(await session.scalars(select(MoneyFlow).where(MoneyFlow.case_id == case_id)))


async def freezes_of(services: Services, case_id: uuid.UUID) -> list[Freeze]:
    async with services.sessions() as session:
        return list(await session.scalars(select(Freeze).where(Freeze.case_id == case_id)))


async def note_step(services: Services, case: Case, at: datetime, kind: str, title: str) -> None:
    """Add a line to the case's timeline."""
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
