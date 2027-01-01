"""What a model request costs, and which case pays for it."""

import uuid

from sqlalchemy import select

from app.db.models import Case, CaseMessage, LLMCallRow, Run
from app.engine.model_costs import RecordingLLMService, working_on
from app.llm.contract import LLMCall, LLMResult, LLMUnavailableError
from app.portal.costs import costs_of_run
from app.portal.failures import failures_of
from tests.city import NOW


def call(cost: float) -> LLMCall:
    return LLMCall(
        purpose="read", model="m-1", input_tokens=10, output_tokens=2, cost_usd=cost, duration_ms=5
    )


class Models:
    async def understand_message(self, cost):
        return LLMResult(output="read", calls=[call(cost)])

    async def review_account(self, cost):
        raise LLMUnavailableError("down", [call(cost)])


async def test_every_request_is_charged_to_its_case(database):
    async with database.sessions.begin() as session:
        run = Run(id=uuid.uuid4(), city_run_id="R-1", status="RUNNING", starts_at=NOW)
        session.add(run)
        await session.flush()
        case = Case(
            id=uuid.uuid4(), run_id=run.id, city_case_id="K-1", kind="THEFT", state="CLOSED",
            caller_bank="BCB", customer_id="C-1", customer_name="A", customer_accounts=[],
            language="ENGLISH", summary="S", opened_at=NOW,
        )  # fmt: skip
        session.add(case)
        await session.flush()
        session.add(
            CaseMessage(
                run_id=run.id, message_id="MSG-1", case_id=case.id, at=NOW, bank="BCB",
                text="T", language="ENGLISH", understanding={},
            )
        )  # fmt: skip
    llm = RecordingLLMService(Models(), database.sessions)
    with working_on(run_id=run.id):
        await llm.understand_message(0.5)  # Documents
        with working_on(message_id="MSG-1"):
            assert (await llm.understand_message(0.25)).output == "read"
            with working_on(case_id=case.id):
                try:
                    await llm.review_account(0.125)
                except LLMUnavailableError:
                    pass
        with working_on(message_id="MSG-2"):
            await llm.understand_message(1)  # A question without a case
    async with database.sessions() as session:
        costs = await costs_of_run(session, run)
        failures = await failures_of(session, run)
        assert len(list(await session.scalars(select(LLMCallRow)))) == 4
    assert (costs["cases_usd"], costs["no_case_usd"], costs["shared_usd"]) == (0.375, 1, 0.5)
    assert costs["total_usd"] == 1.875
    assert costs["by_case"] == [
        {"case_id": str(case.id), "city_case_id": "K-1", "calls": 2, "cost_usd": 0.375}
    ]
    assert [(f["type"], f["recovered"]) for f in failures] == [("LLM_FAILED", True)]
