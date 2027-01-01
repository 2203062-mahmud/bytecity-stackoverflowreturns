"""Resolves actions whose result is unknown, and actions whose result is late."""

import logging
import uuid

from sqlalchemy import select

from app.city.errors import CityError, OutcomeUnknownError
from app.city.rate_limit import Priority
from app.db.models import Action, Case, Freeze, Run
from app.engine.handlers import Services

logger = logging.getLogger(__name__)


async def recover_run(services: Services, run_id: uuid.UUID) -> None:
    async with services.sessions() as session:
        run = await session.get_one(Run, run_id)
        unknown = list(
            await session.scalars(
                select(Action).where(Action.run_id == run_id, Action.status == "UNKNOWN")
            )
        )
        late = list(
            await session.scalars(
                select(Action).where(
                    Action.run_id == run_id,
                    Action.status == "SENT",
                    Action.city_action_id.is_not(None),
                )
            )
        )
    for action in unknown:
        await _resolve_unknown(services, run, action)
    for action in late:
        await _check_late(services, run, action)


async def _resolve_unknown(services: Services, run: Run, action: Action) -> None:
    case = await _case(services, action.case_id)
    if action.type == "REQUEST_FREEZE":
        await _reconcile_freeze(services, run, case, action)
        return
    if action.type in {"CONFIRM_FREEZE", "RELEASE_FREEZE"}:
        await _reconcile_freeze_status(services, run, action)
        return
    await _resend(services, run, case, action)


async def _reconcile_freeze(services: Services, run: Run, case: Case, action: Action) -> None:
    """Ask the banks what they received, and resend only what is missing."""
    async with services.sessions() as session:
        listing = await session.scalar(
            select(Action).where(
                Action.case_id == case.id,
                Action.type == "LIST_REQUESTS",
                Action.status.in_(["SENT", "PENDING", "UNKNOWN"]),
            )
        )
    if listing:
        return
    from app.engine.theft import _send_action

    await _send_action(services, case, {"type": "LIST_REQUESTS"}, Priority.FREEZE)
    logger.info("Run %s: listing freeze requests after an unknown result", run.city_run_id)


async def apply_request_list(services: Services, case_id: uuid.UUID, requests: list[dict]) -> None:
    """Count matching requests. Resend a freeze only when the bank has fewer than we sent."""
    async with services.sessions() as session:
        case = await session.get_one(Case, case_id)
        unknown = list(
            await session.scalars(
                select(Action).where(
                    Action.case_id == case_id,
                    Action.type == "REQUEST_FREEZE",
                    Action.status == "UNKNOWN",
                )
            )
        )
        known = list(
            await session.scalars(
                select(Action).where(
                    Action.case_id == case_id,
                    Action.type == "REQUEST_FREEZE",
                    Action.status.in_(["SENT", "DONE"]),
                )
            )
        )
    run = await _run(services, case.run_id)
    for action in unknown:
        matches = [
            item
            for item in requests
            if item.get("account_id") == action.body.get("account_id")
            and item.get("amount") == action.body.get("amount")
            and item.get("basis") == action.body.get("basis")
        ]
        already = [
            item
            for item in known
            if item.body.get("account_id") == action.body.get("account_id")
            and item.body.get("amount") == action.body.get("amount")
            and item.body.get("basis") == action.body.get("basis")
        ]
        if len(matches) > len(already):
            async with services.sessions.begin() as session:
                stored = await session.get_one(Action, action.id)
                stored.status = "SENT"
            logger.info("Adopted an unknown freeze on %s", action.body.get("account_id"))
        else:
            await _resend(services, run, case, action)


async def _reconcile_freeze_status(services: Services, run: Run, action: Action) -> None:
    freeze_id = action.body.get("freeze_id")
    if not freeze_id:
        return
    try:
        freeze = await services.city.freeze(run.city_run_id, freeze_id)
    except (CityError, OutcomeUnknownError):
        return
    status = freeze.get("status")
    done = (action.type == "RELEASE_FREEZE" and status == "RELEASED") or (
        action.type == "CONFIRM_FREEZE"
        and freeze.get("kind") == "PERMANENT"
        and status != "UNDER_REVIEW"
    )
    if not done:
        case = await _case(services, action.case_id)
        await _resend(services, run, case, action)
        return
    async with services.sessions.begin() as session:
        stored = await session.get_one(Action, action.id)
        stored.status = "DONE"
        stored.result = {"status": "ACCEPTED"}
        row = await session.scalar(
            select(Freeze).where(Freeze.run_id == run.id, Freeze.city_freeze_id == freeze_id)
        )
        if row and action.type == "RELEASE_FREEZE":
            row.status = "RELEASED"
        if row and action.type == "CONFIRM_FREEZE":
            row.kind = "PERMANENT"
            row.status = "ACTIVE"
            row.basis = action.body["basis"]
            row.expires_at = None


async def _check_late(services: Services, run: Run, action: Action) -> None:
    try:
        current = await services.city.action(run.city_run_id, action.city_action_id)
    except (CityError, OutcomeUnknownError):
        return
    if current.get("result") is None:
        return
    async with services.sessions.begin() as session:
        stored = await session.get_one(Action, action.id)
        stored.status = "DONE"
        stored.result = current["result"]


async def _resend(services: Services, run: Run, case: Case, action: Action) -> None:
    try:
        answer = await services.city.start_action(
            run.city_run_id,
            case.city_case_id,
            action.body,
            idempotency_key=action.idempotency_key,
            priority=Priority.FREEZE,
        )
    except OutcomeUnknownError:
        return
    except CityError as error:
        logger.warning("Retry of %s failed: %s", action.type, error)
        return
    async with services.sessions.begin() as session:
        stored = await session.get_one(Action, action.id)
        stored.status = "SENT"
        stored.city_action_id = answer.get("action_id")


async def _case(services: Services, case_id: uuid.UUID) -> Case:
    async with services.sessions() as session:
        return await session.get_one(Case, case_id)


async def _run(services: Services, run_id: uuid.UUID) -> Run:
    async with services.sessions() as session:
        return await session.get_one(Run, run_id)
