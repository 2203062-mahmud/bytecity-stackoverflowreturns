"""What the language models cost: for each case, for plain replies, and for reading documents."""

from collections import defaultdict

from sqlalchemy import select

from app.db.models import Case, CaseMessage, LLMCallRow, Run


async def costs_of_run(session, run: Run) -> dict:
    calls = list(await session.scalars(select(LLMCallRow).where(LLMCallRow.run_id == run.id)))
    case_of = await _case_of_each_message(session, run)
    names = {
        case.id: case.city_case_id
        for case in await session.scalars(select(Case).where(Case.run_id == run.id))
    }
    by_case, by_model = defaultdict(list), defaultdict(list)
    no_case, shared = [], []
    for call in calls:
        by_model[call.model].append(call)
        case_id = call.case_id or case_of.get(call.message_id)
        if case_id:
            by_case[case_id].append(call)
        elif call.message_id:
            no_case.append(call)
        else:
            shared.append(call)
    return {
        "total_usd": _usd(calls),
        "cases_usd": _usd(call for group in by_case.values() for call in group),
        "no_case_usd": _usd(no_case),
        "shared_usd": _usd(shared),
        "by_model": [
            {
                "model": model,
                "calls": len(group),
                "input_tokens": sum(call.input_tokens for call in group),
                "output_tokens": sum(call.output_tokens for call in group),
                "cost_usd": _usd(group),
            }
            for model, group in sorted(by_model.items())
        ],
        "by_case": [
            {
                "case_id": str(case_id),
                "city_case_id": names[case_id],
                "calls": len(group),
                "cost_usd": _usd(group),
            }
            for case_id, group in by_case.items()
        ],
    }


async def _case_of_each_message(session, run: Run) -> dict:
    """A message is read before its case is opened, so the cost is matched afterwards."""
    links = await session.scalars(select(CaseMessage).where(CaseMessage.run_id == run.id))
    return {link.message_id: link.case_id for link in links}


def _usd(calls) -> float:
    return round(sum(call.cost_usd for call in calls), 6)
