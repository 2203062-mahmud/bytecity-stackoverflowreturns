"""Resolves actions whose result is unknown, and actions whose result is late."""

import logging
import uuid
from datetime import datetime

from sqlalchemy import and_, or_, select

from app.city.errors import CityError, OutcomeUnknownError
from app.city.rate_limit import Priority
from app.db.models import Action, Case, Freeze, Run
from app.engine.accepted_freeze import record_accepted_freeze
from app.engine.action_log import actions_of, is_open
from app.engine.handlers import Services

logger = logging.getLogger(__name__)


async def recover_run(services: Services, run_id: uuid.UUID) -> None:
    async with services.sessions() as session:
        run = await session.get_one(Run, run_id)
        unknown = list(
            await session.scalars(select(Action).where(Action.run_id == run_id, _has_no_answer()))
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


def _has_no_answer():
    """The bank didn't answer, or we stopped while sending. No event will tell the result."""
    adopted = and_(Action.status == "SENT", Action.city_action_id.is_(None))
    return or_(Action.status.in_(["UNKNOWN", "PENDING"]), adopted)


async def _resolve_unknown(services: Services, run: Run, action: Action) -> None:
    if action.type == "REQUEST_FREEZE":
        await list_requests(services, action.case_id)
        return
    if action.type in {"CONFIRM_FREEZE", "RELEASE_FREEZE"}:
        await _reconcile_freeze_status(services, run, action)
        return
    await _resend(services, run, await _case(services, action.case_id), action)


async def list_requests(services: Services, case_id: uuid.UUID) -> None:
    """Ask the banks what they received, unless we are already waiting for that."""
    from app.engine.theft import _send_action

    if any(is_open(action) for action in await actions_of(services, case_id, "LIST_REQUESTS")):
        return
    case = await _case(services, case_id)
    await _send_action(services, case, {"type": "LIST_REQUESTS"}, Priority.FREEZE)
    logger.info("Case %s: listing freeze requests after an unknown result", case.city_case_id)


async def apply_request_list(services: Services, case_id: uuid.UUID, requests: list[dict]) -> bool:
    """Take the banks' answers from the list, and resend only what never reached them.

    True if a bank is still deciding. Then only a later list can tell its answer.
    """
    case = await _case(services, case_id)
    run = await _run(services, case.run_id)
    actions = await actions_of(services, case_id, "REQUEST_FREEZE")
    unanswered = [a for a in actions if is_open(a) and a.city_action_id is None]
    left = _without_answered(requests, [a for a in actions if a not in unanswered])
    still_deciding = False
    for action in unanswered:
        received = next((item for item in left if _same_request(item, action)), None)
        if received is None:
            await _resend(services, run, case, action)
            continue
        left.remove(received)
        await _take_answer(services, action, received)
        still_deciding = still_deciding or received["status"] == "PENDING"
    return still_deciding


def _without_answered(requests: list[dict], answered: list[Action]) -> list[dict]:
    """The listed requests that don't belong to an action whose result we get as an event."""
    left = list(requests)
    for action in answered:
        same = [item for item in left if _same_request(item, action)]
        freeze_id = (action.result or {}).get("freeze_id")
        # Prefer the same freeze, or two equal requests could swap their answers.
        same.sort(key=lambda item: item.get("freeze_id") != freeze_id)
        if same:
            left.remove(same[0])
    return left


def _same_request(item: dict, action: Action) -> bool:
    return all(
        item.get(name) == action.body.get(name) for name in ("account_id", "amount", "basis")
    )


def _mark_recovered(action: Action, how: str) -> None:
    """Call it before the status changes: only an unknown result counts as a failure."""
    if action.status == "UNKNOWN":
        action.recovery = how


async def _take_answer(services: Services, action: Action, received: dict) -> None:
    async with services.sessions.begin() as session:
        stored = await session.get_one(Action, action.id)
        _mark_recovered(stored, "Found in the bank's list of freeze requests")
        if received["status"] == "PENDING":
            stored.status = "SENT"
            return
        stored.status = "DONE"
        stored.result = {
            name: received[name]
            for name in ("status", "freeze_id", "kind", "renewed", "reason")
            if name in received
        }
        if received["status"] == "ACCEPTED":
            # The list has no acceptance time. Counting from the request renews a bit early.
            sent_at = datetime.fromisoformat(received["sent_at"])
            await record_accepted_freeze(session, stored, sent_at)
    logger.info("Took the bank's answer on %s from the list", action.body["account_id"])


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
        _mark_recovered(stored, "The freeze itself showed that it had worked")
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
        _mark_recovered(stored, "Sent again, and it arrived")
        stored.status = "SENT"
        stored.city_action_id = answer.get("action_id")


async def _case(services: Services, case_id: uuid.UUID) -> Case:
    async with services.sessions() as session:
        return await session.get_one(Case, case_id)


async def _run(services: Services, run_id: uuid.UUID) -> Run:
    async with services.sessions() as session:
        return await session.get_one(Run, run_id)
