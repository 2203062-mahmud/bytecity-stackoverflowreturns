"""Every model call is paid for by a case, by a simple reply or by the run's documents."""

from sqlalchemy import select

from app.db.models import LLMCallRow
from app.engine.model_costs import RecordingLLMService, working_on
from app.llm.contract import Intent, LLMCall, LLMResult, LLMUnavailableError, StoryType
from app.llm.fallback import FallbackLLMService
from app.rules.load import load_run_documents
from tests.city import World, rule
from tests.portal import open_portal


def call(purpose: str, cost: float) -> LLMCall:
    return LLMCall(
        purpose=purpose, model="m-1", input_tokens=100, output_tokens=10, cost_usd=cost,
        duration_ms=5,
    )  # fmt: skip


class PaidModels(FallbackLLMService):
    async def understand_message(self, message):
        reading = (await super().understand_message(message)).output
        intent = Intent.THEFT_REPORT if "stolen" in message.text else Intent.SPAM
        update = {"intent": intent, "story": StoryType.UNAUTHORISED}
        calls = [call("understand_message", 0.001)]
        return LLMResult(output=reading.model_copy(update=update), calls=calls)

    async def review_account(self, account):
        raise LLMUnavailableError("down", [call("review_account", 0.02)])

    async def compile_document(self, document):
        result = await super().compile_document(document)
        return LLMResult(output=result.output, calls=[call("compile_document", 0.3)])


async def test_costs_are_kept_and_shared_out(database):
    world = World(database, RecordingLLMService(PaidModels(), database.sessions))
    await world.start(rule("DW-C11", "FREEZE", ["TRACE"]))
    world.city.documents = [
        {"id": "DW-C11", "issuer": "DOEL", "title": "Fraud circular", "issued": "2026-01-01",
         "effective": "2026-01-01", "body": "When to freeze an account."}
    ]  # fmt: skip
    with working_on(run_id=world.run_id):
        await load_run_documents(world.services, world.run_id, "R-1")
    world.city.open_account("DW-3")
    world.city.pay("TX-1", "2027-01-01T23:01", 30000, "BC-1", "DW-3")
    with working_on(run_id=world.run_id, message_id="MSG-1"):
        await world.writes("My money was stolen", "BC-1", ref="TX-1")
    with working_on(run_id=world.run_id, message_id="MSG-2"):
        await world.writes("Win a prize", "BC-1")

    [case] = await world.cases()
    async with database.sessions() as session:
        calls = list(await session.scalars(select(LLMCallRow)))
    reviews = sum(row.purpose == "review_account" for row in calls)
    assert reviews  # A failed review costs money too.
    case_cost = round(0.001 + 0.02 * reviews, 6)
    async with open_portal(database) as portal:
        await portal.sign_in("ADMIN")
        costs = await portal.read("/admin/costs")
        assert (costs["cases_usd"], costs["no_case_usd"], costs["shared_usd"]) == (
            case_cost, 0.001, 0.3,
        )  # fmt: skip
        assert costs["total_usd"] == round(case_cost + 0.301, 6)
        assert [(row["city_case_id"], row["calls"]) for row in costs["by_case"]] == [
            ("K-1", 1 + reviews)
        ]
        assert costs["by_model"][0]["calls"] == len(calls)
        assert (await portal.read("/admin/overview"))["llm_cost_usd"] == costs["total_usd"]
        assert (await portal.read(f"/cases/{case.id}"))["llm_cost_usd"] == case_cost
        await portal.sign_in("DOEL")  # A bank on the trail doesn't see what the case cost.
        assert "llm_cost_usd" not in await portal.read(f"/cases/{case.id}")
