"""Everything that happened in a case, in the order of the city's clock."""

from datetime import timedelta

from sqlalchemy import select

from app.db.models import Action, Case, CaseMessage, Decision, Run, Timeline
from app.portal.visibility import BANK_NAMES, Viewer, bank_of, city_stamp, stamp

SHOWN_STATUS = {"SENT": "PENDING"}


async def build_timeline(session, case: Case, viewer: Viewer) -> list[dict]:
    run = await session.get_one(Run, case.run_id)
    items = []
    if viewer.hears_the_caller:
        for message in await _rows(session, CaseMessage, case):
            detail = {"message_id": message.message_id}
            items.append(_step(stamp(message.at), "MESSAGE", "Caller message received", detail))
        for note in await _rows(session, Timeline, case):
            items.append(_step(stamp(note.at), note.type, viewer.text(note.title), None))
    for decision in await _rows(session, Decision, case):
        if viewer.may_read_about(decision.account_id):
            items.append(_decision_step(decision, viewer))
    amounts = {}
    for action in await _rows(session, Action, case):
        account = action.body.get("account_id") or amounts.get(action.body.get("freeze_id"))
        if (action.result or {}).get("freeze_id"):
            amounts[action.result["freeze_id"]] = account
        if viewer.may_read_about(account):
            items.append(_action_step(action, account, run, viewer))
    items.sort(key=lambda item: item["at"])
    if case.closed_at:
        outcome = case.outcome or "CLOSED"
        close = _step(stamp(case.closed_at), "CLOSE", outcome, None, result=case.outcome)
        # The last requests are stamped moments later. A rule change can add steps after the close.
        latest = stamp(case.closed_at + timedelta(minutes=1))
        items.insert(sum(item["at"] <= latest for item in items), close)
    return [{**item, "seq": number} for number, item in enumerate(items, 1)]


async def _rows(session, table, case: Case) -> list:
    order = getattr(table, "created_at", None) or table.at
    return list(
        await session.scalars(select(table).where(table.case_id == case.id).order_by(order))
    )


def _decision_step(decision: Decision, viewer: Viewer) -> dict:
    title = decision.reason if viewer.hears_the_caller else "Decision on this bank's account"
    detail = {"account": viewer.account(decision.account_id), "basis": decision.basis}
    step = _step(
        stamp(decision.at), "DECISION", viewer.text(title), detail, result=decision.verdict
    )
    return step | {"decision_id": str(decision.id)}


def _action_step(action: Action, account: str | None, run: Run, viewer: Viewer) -> dict:
    result = action.result or {}
    answer = ", ".join(
        str(part)
        for part in (result.get("status"), result.get("kind"), result.get("reason"))
        if part
    )
    step = _step(
        city_stamp(run, action.created_at),
        "ACTION",
        viewer.text(_title(action, account)),
        {
            "action_type": action.type,
            "account": viewer.account(account),
            "basis": action.body.get("basis"),
            "evidence": [viewer.text(item) for item in action.body.get("evidence", [])],
        },
        result=answer or result.get("error"),
        status=SHOWN_STATUS.get(action.status, action.status),
    )
    return step | {"finished_at": stamp(action.finished_at)}


def _title(action: Action, account: str | None) -> str:
    bank = BANK_NAMES.get(bank_of(account) or "", "the bank")
    amount = f"{action.body.get('amount') or 0:,} Tk"
    titles = {
        "REQUEST_FREEZE": f"Asked {bank} to freeze {amount} on {account}",
        "CONFIRM_FREEZE": f"Asked {bank} to make freeze {action.body.get('freeze_id')} permanent",
        "RELEASE_FREEZE": f"Asked to release freeze {action.body.get('freeze_id')}",
        "ESCALATE": f"Asked for approval to freeze {amount} on {account}",
        "WATCH_ACCOUNT": f"Started to watch {account}",
        "ASK_CALLER": f"Asked the caller: {in_words(action.body.get('info'))}",
        "LIST_REQUESTS": "Asked the banks which freeze requests they received",
    }
    return titles.get(action.type, in_words(action.type))


def in_words(code: str | None) -> str:
    return (code or "").replace("_", " ").lower()


def _step(at, kind, title, detail, *, result=None, status="DONE") -> dict:
    return {
        "seq": 0,
        "at": at,
        "finished_at": at,
        "type": kind,
        "title": title,
        "result": result,
        "status": status,
        "decision_id": None,
        "detail": detail,
    }
