"""Starts actions. Each one is stored first, so an answer or a failure is never lost."""

import logging
from datetime import UTC, datetime
from uuid import uuid4

from app.city.errors import CityError, OutcomeUnknownError
from app.city.rate_limit import Priority
from app.db.models import Action, Case, Run
from app.engine.action_log import actions_of, is_open
from app.engine.handlers import Services
from app.engine.lookups import city_time

logger = logging.getLogger(__name__)

# The bank did nothing, but may do it later. `recover.py` sends these again.
TRY_AGAIN = {"BANK_UNAVAILABLE", "SLOW_DOWN", "NO_CONNECTION"}
LONGEST_WATCH = 30


async def send_action(services: Services, case: Case, body: dict, priority: Priority) -> None:
    async with services.sessions.begin() as session:
        action = Action(
            run_id=case.run_id,
            case_id=case.id,
            type=body["type"],
            body=body,
            idempotency_key=str(uuid4()),
            status="PENDING",
            created_at=datetime.now(UTC),
        )
        session.add(action)
    await deliver(services, case, action, priority)


async def deliver(services: Services, case: Case, action: Action, priority: Priority) -> None:
    """Send a stored action, also for a second time: the same key never does the work twice."""
    async with services.sessions() as session:
        run = await session.get_one(Run, case.run_id)
    sent = {}
    try:
        answer = await services.city.start_action(
            run.city_run_id,
            case.city_case_id,
            action.body,
            idempotency_key=action.idempotency_key,
            priority=priority,
        )
        sent = {"status": "SENT", "city_action_id": answer.get("action_id")}
    except OutcomeUnknownError:
        sent = {"status": "UNKNOWN", "problem": "BANK_TIMEOUT"}
    except CityError as error:
        status = "PENDING" if error.code in TRY_AGAIN else "FAILED"
        result = {"error": error.code, "message": error.message}
        sent = {"status": status, "problem": error.code, "result": result}
        logger.warning("%s was not accepted: %s", action.type, error)
    async with services.sessions.begin() as session:
        stored = await session.get_one(Action, action.id)
        for name, value in sent.items():
            setattr(stored, name, value)


async def ask(services: Services, case: Case, info: str) -> None:
    """Ask the caller once. A question that the city refused is asked again next time."""
    questions = await actions_of(services, case.id, "ASK_CALLER", info=info)
    if all(question.status == "FAILED" for question in questions) and len(questions) < 3:
        await send_action(services, case, {"type": "ASK_CALLER", "info": info}, Priority.NORMAL)


async def watch(services: Services, case: Case, account_id: str) -> None:
    """Hear about the next transfer at once. A new watch starts when the last one has ended."""
    watches = await actions_of(services, case.id, "WATCH_ACCOUNT", account_id=account_id)
    if watches and not await _has_ended(services, case, watches[-1]):
        return
    request = {"type": "WATCH_ACCOUNT", "account_id": account_id, "minutes": LONGEST_WATCH}
    await send_action(services, case, request, Priority.NORMAL)


async def _has_ended(services: Services, case: Case, watch: Action) -> bool:
    """False for a watch that the city refused, because it would refuse the next one too."""
    ends_at = (watch.result or {}).get("ends_at")
    if is_open(watch) or not ends_at:
        return False
    return datetime.fromisoformat(ends_at) <= await city_time(services, case.run_id)


async def escalate(
    services: Services, case: Case, account_id: str, traces: list[str], amount: int
) -> None:
    request = {
        "type": "ESCALATE",
        "account_id": account_id,
        "amount": amount,
        "evidence": list(traces),
    }
    await send_action(services, case, request, Priority.FREEZE)
