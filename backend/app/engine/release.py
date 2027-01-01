"""Handles a request to release a freeze."""

import logging
from datetime import datetime

from sqlalchemy import select

from app.city.rate_limit import Priority
from app.db.models import Case, Freeze
from app.engine.handlers import Services
from app.engine.theft import _account, _ask, _city_run, _close, _open_case, _send_action
from app.rules.load import policies_for

logger = logging.getLogger(__name__)


async def handle_release(services: Services, event, payload, understanding) -> None:
    case = await _open_case(services, event, payload, understanding, None)
    async with services.sessions.begin() as session:
        stored = await session.get_one(Case, case.id)
        stored.kind = "RELEASE_REQUEST"
        stored.state = "VERIFYING"
    city_run = await _city_run(services, case.run_id)
    owned = list(payload["customer"]["accounts"])
    target = None
    for account_id in owned:
        record = await _account(services, case.run_id, city_run, account_id)
        freezes = record.get("freezes") or record.get("own_freezes") or []
        if freezes:
            target = (account_id, record, freezes[0])
            break
    if target is None:
        await _ask(services, case, "RECENT_ACTIVITY")
        return
    account_id, record, freeze = target
    if account_id not in owned:
        await _refuse(services, case, event.at, "The caller does not own this account")
        return
    if not case.statement_id:
        await _ask(services, case, "SOURCE_OF_MONEY")
        return
    policies = await policies_for(services, case.run_id, record["bank"])
    release = next((p for p in policies if p.action == "RELEASE"), None)
    evidence = [account_id]
    if case.statement_id:
        evidence.append(case.statement_id)
    freeze_id = freeze.get("freeze_id") or freeze.get("id")
    if not freeze_id or release is None:
        await _refuse(
            services, case, event.at, "The release rule or the freeze could not be confirmed"
        )
        return
    await _send_action(
        services,
        case,
        {
            "type": "RELEASE_FREEZE",
            "freeze_id": freeze_id,
            "reason": "The caller's explanation matches the account records.",
            "evidence": evidence,
        },
        Priority.FREEZE,
    )


async def resume_release(
    services: Services,
    case: Case,
    at: datetime,
    *,
    closing: bool,
    notify_city: bool = True,
) -> None:
    from sqlalchemy import select

    from app.db.models import Action

    async with services.sessions() as session:
        pending = await session.scalar(
            select(Action).where(
                Action.case_id == case.id,
                Action.status.in_(["SENT", "PENDING", "UNKNOWN"]),
            )
        )
        released = await session.scalar(
            select(Action).where(
                Action.case_id == case.id,
                Action.type == "RELEASE_FREEZE",
                Action.status == "DONE",
            )
        )
    if pending and not closing:
        return
    if released and (released.result or {}).get("status") == "ACCEPTED":
        await _close(services, case, [], [], at, notify_city=notify_city)
        return
    if case.statement_id:
        await handle_release_existing(services, case, at)
        return
    if closing:
        await _close(services, case, [], [], at, notify_city=notify_city)


async def handle_release_existing(services: Services, case: Case, at: datetime) -> None:
    city_run = await _city_run(services, case.run_id)
    for account_id in case.customer_accounts:
        record = await _account(services, case.run_id, city_run, account_id)
        freezes = record.get("freezes") or record.get("own_freezes") or []
        if not freezes:
            continue
        freeze_id = freezes[0].get("freeze_id") or freezes[0].get("id")
        evidence = [account_id]
        if case.statement_id:
            evidence.append(case.statement_id)
        await _send_action(
            services,
            case,
            {
                "type": "RELEASE_FREEZE",
                "freeze_id": freeze_id,
                "reason": "The caller's explanation matches the account records.",
                "evidence": evidence,
            },
            Priority.FREEZE,
        )
        return
    await _close(services, case, [], [], at)


async def finish_release(services: Services, case: Case, at: datetime, released: bool) -> None:
    async with services.sessions() as session:
        freezes = list(await session.scalars(select(Freeze).where(Freeze.case_id == case.id)))
    case.kind = "RELEASE_REQUEST"
    # Reuse the theft closer with an explicit outcome by setting amounts.
    if released:
        case.amount_stolen = 0
    await _close(services, case, freezes, [], at)


async def _refuse(services: Services, case: Case, at: datetime, reason: str) -> None:
    logger.info("Release refused for %s: %s", case.city_case_id, reason)
    await _close(services, case, [], [], at)
