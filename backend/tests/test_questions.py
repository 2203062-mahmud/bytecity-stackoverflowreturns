"""Customer questions are answered from what customers may read, and notices count today."""

import uuid
from datetime import date, timedelta

import pytest

from app.db.models import Document, Notice
from app.engine.questions import answer_from_documents, public_sources
from app.llm.contract import Answer, LLMCall, LLMResult, LLMUnavailableError
from tests.city import NOW, World

TODAY = NOW.date()
QUESTION = {
    "text": "Are the branches open on Sunday?", "bank": "NEON", "at": NOW.isoformat(),
}  # fmt: skip


def document(id: str, title: str, text: str, issuer: str = "NEON") -> Document:
    return Document(
        id=id, issuer=issuer, title=title, issued=date(2026, 1, 1), effective=date(2026, 1, 1),
        format="TEXT", text=text,
    )  # fmt: skip


def notice(body: str, starts: date | None = None, ends: date | None = None, bank="NEON") -> Notice:
    return Notice(
        bank=bank, title="Branches", body=body, starts_on=starts, ends_on=ends,
        updated_by=uuid.uuid4(),
    )  # fmt: skip


@pytest.fixture
async def world(database) -> World:
    world = World(database)
    await world.start()
    async with database.sessions.begin() as session:
        for row in (
            document("NB-M12", "What Neon Costs", "A card costs 300 Tk.\n\nTransfers are free."),
            document("NB-M14", "Loans", "Loan branches rules.\n\nBranches are open on Monday."),
            document("NB-M10", "Complaints: Team Guide", "Branches open Sunday for staff."),
            document("NB-C14", "Circular 14: Temporary freezes", "Branches freeze on Sunday."),
            document("DW-M01", "Doel", "Branches open Sunday.", issuer="DOEL"),
        ):
            row.run_id = world.run_id
            session.add(row)
        session.add(notice("Our branches are open this Sunday until 2 PM.", TODAY, TODAY))
        session.add(notice("Old branches notice", None, TODAY - timedelta(days=1)))
        session.add(notice("Future branches notice", TODAY + timedelta(days=1)))
        session.add(notice("Another bank's branches notice", bank="SKY"))
    return world


async def test_only_what_customers_may_read_today_is_a_source(world):
    sources = await public_sources(world.services, world.run_id, "NEON")
    assert [s.title for s in sources] == ["Branches", "What Neon Costs", "Loans"]
    assert sources[0].text.startswith("Our branches")


async def test_the_model_answers_from_those_sources(world):
    class Model:
        async def answer_question(self, question):
            self.sources = question.sources
            call = LLMCall(
                purpose="a", model="m", input_tokens=1, output_tokens=1, cost_usd=0, duration_ms=1
            )
            return LLMResult(output=Answer(found=True, message="Yes, until 2 PM."), calls=[call])

    model = Model()
    object.__setattr__(world.services, "llm", model)
    answer = await answer_from_documents(world.services, world.run_id, QUESTION, "ENGLISH")
    assert answer == "Yes, until 2 PM."
    assert model.sources[0].text.startswith("Our branches")


async def test_without_models_the_best_paragraph_is_quoted(world):
    class Down:
        async def answer_question(self, question):
            raise LLMUnavailableError("down")

    object.__setattr__(world.services, "llm", Down())
    answer = await answer_from_documents(world.services, world.run_id, QUESTION, "ENGLISH")
    assert answer == "According to Branches: Our branches are open this Sunday until 2 PM."
    nothing = {**QUESTION, "text": "Xyzzy plugh?"}
    answer = await answer_from_documents(world.services, world.run_id, nothing, "ENGLISH")
    assert "could not find" in answer
