"""Adds up what the model calls of a run cost."""

import uuid
from collections import defaultdict

from app.db.models import LLMCallRow

# Reading the bank documents serves every case, so it belongs to none of them.
SHARED = "compile_document"


def cost_report(calls: list[LLMCallRow], city_case_ids: dict[uuid.UUID, str]) -> dict:
    by_model: dict[str, list[LLMCallRow]] = defaultdict(list)
    by_case: dict[uuid.UUID, list[LLMCallRow]] = defaultdict(list)
    for call in calls:
        by_model[call.model].append(call)
        if call.case_id:
            by_case[call.case_id].append(call)
    shared = [call for call in calls if call.purpose == SHARED]
    replies = [call for call in calls if call.case_id is None and call.purpose != SHARED]
    return {
        "total_usd": _cost(calls),
        "cases_usd": _cost([call for call in calls if call.case_id]),
        "no_case_usd": _cost(replies),
        "shared_usd": _cost(shared),
        "by_model": [
            {
                "model": model,
                "calls": len(rows),
                "input_tokens": sum(row.input_tokens for row in rows),
                "output_tokens": sum(row.output_tokens for row in rows),
                "cost_usd": _cost(rows),
            }
            for model, rows in by_model.items()
        ],
        "by_case": [
            {
                "case_id": str(case_id),
                "city_case_id": city_case_ids[case_id],
                "calls": len(rows),
                "cost_usd": _cost(rows),
            }
            for case_id, rows in by_case.items()
        ],
    }


def _cost(calls: list[LLMCallRow]) -> float:
    return round(sum(call.cost_usd for call in calls), 6)
