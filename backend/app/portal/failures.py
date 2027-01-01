"""What went wrong in a run, and whether the system recovered."""

from sqlalchemy import select

from app.db.models import Action, Event, Freeze, LLMCallRow, Run
from app.portal.timeline import in_words
from app.portal.visibility import bank_of, city_stamp, stamp

ANSWERED = {"SENT", "DONE"}
NOT_THERE = {"BANK_TIMEOUT", "BANK_UNAVAILABLE", "NO_CONNECTION", "SLOW_DOWN"}
RECOVERY = {
    "BANK_TIMEOUT": "Checked what the bank had received, then continued",
    "LLM_FAILED": "The built-in rules decided instead",
}


async def failures_of(session, run: Run, kind: str | None = None) -> list[dict]:
    """Newest first."""
    items = [
        *await _events(session, run),
        *await _actions(session, run),
        *await _lapsed_freezes(session, run),
        *await _model_calls(session, run),
    ]
    items = [item for item in items if kind is None or item["type"] == kind]
    return sorted(items, key=lambda item: item["at"], reverse=True)


async def _events(session, run: Run) -> list[dict]:
    events = await session.scalars(
        select(Event).where(Event.run_id == run.id, Event.error.is_not(None))
    )
    return [
        _failure(
            event.id,
            stamp(event.at),
            "INTERNAL",
            event.error,
            bank=event.payload.get("bank"),
            recovery=event.recovery,
        )
        for event in events
    ]


async def _actions(session, run: Run) -> list[dict]:
    """Requests with no answer, requests that were refused, and freezes that a bank rejected."""
    items = []
    for action in await session.scalars(select(Action).where(Action.run_id == run.id)):
        bank = bank_of(action.body.get("account_id"))
        at = city_stamp(run, action.created_at)
        what = in_words(action.type)
        result = action.result or {}
        if action.problem:
            kind = action.problem if action.problem in NOT_THERE else "ACTION_REJECTED"
            kind = kind if kind in {"BANK_TIMEOUT", "ACTION_REJECTED"} else "BANK_UNAVAILABLE"
            recovery = action.recovery or RECOVERY.get(kind, "Sent again until the bank took it")
            recovered = action.status in ANSWERED
            lost = kind == "BANK_TIMEOUT"
            summary = f"{action.type} ended as UNKNOWN" if lost else f"{what}: {action.problem}"
            items.append(
                _failure(
                    action.id, at, kind, summary, bank=bank,
                    case=action.case_id, recovery=recovery if recovered else None,
                )
            )  # fmt: skip
        elif result.get("status") == "REJECTED":
            summary = f"The bank refused: {what} ({result.get('reason')})"
            items.append(
                _failure(action.id, at, "ACTION_REJECTED", summary, bank=bank, case=action.case_id)
            )
    return items


async def _lapsed_freezes(session, run: Run) -> list[dict]:
    freezes = await session.scalars(
        select(Freeze).where(Freeze.run_id == run.id, Freeze.status == "LAPSED")
    )
    return [
        _failure(
            freeze.id,
            stamp(freeze.expires_at) or stamp(run.starts_at),
            "FREEZE_LAPSED",
            f"A temporary freeze of {freeze.amount:,} Tk ended without being confirmed",
            bank=freeze.bank,
            case=freeze.case_id,
        )
        for freeze in freezes
    ]


async def _model_calls(session, run: Run) -> list[dict]:
    calls = await session.scalars(
        select(LLMCallRow).where(LLMCallRow.run_id == run.id, LLMCallRow.failed.is_(True))
    )
    return [
        _failure(
            call.id,
            city_stamp(run, call.created_real),
            "LLM_FAILED",
            f"{call.model} gave no usable answer to: {in_words(call.purpose)}",
            case=call.case_id,
            recovery=RECOVERY["LLM_FAILED"],
        )
        for call in calls
    ]


def _failure(id, at, kind, summary, *, bank=None, case=None, recovery=None) -> dict:
    return {
        "id": str(id),
        "at": at,
        "type": kind,
        "bank": bank,
        "case_id": str(case) if case else None,
        "summary": summary,
        "recovered": recovery is not None,
        "recovery": recovery,
    }
