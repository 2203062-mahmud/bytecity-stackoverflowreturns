"""When an account is frozen, watched or left alone, and who decides."""

from datetime import datetime

import pytest
from sqlalchemy import select

from app.db.models import Action, Case, Decision, MoneyFlow, Run
from app.db.session import Database
from app.engine.freezing import record_decision
from app.engine.handlers import Services
from app.engine.judgement import Judgement, judge_account
from app.engine.theft import continue_case
from app.investigate.signals import AccountFacts
from app.llm.contract import (
    AccountReview,
    AccountReviewInput,
    Confidence,
    LLMCall,
    LLMResult,
    LLMUnavailableError,
    Verdict,
)

ARRIVED = datetime.fromisoformat("2027-01-01T22:51:00+06:00")
CALL = LLMCall(
    purpose="review_account", model="test", input_tokens=1, output_tokens=1, cost_usd=0,
    duration_ms=1,
)  # fmt: skip


def transfer(ref: str, at: str, direction: str, amount: int, other: str) -> dict:
    return {"ref": ref, "at": f"{at}:00+06:00", "dir": direction, "amount": amount,
            "other": other, "other_bank": "NEON", "memo": ""}  # fmt: skip


STOLEN = transfer("TX-9", "2027-01-01T22:51", "IN", 20000, "NB-1")
CASHED_OUT = transfer("TX-10", "2027-01-01T22:58", "OUT", 15000, "CASH")
A_LITTLE_LEFT = transfer("TX-11", "2027-01-01T22:55", "OUT", 2000, "CASH")


def facts(*transfers: dict, account_type: str = "STUDENT", usual: int = 5000) -> AccountFacts:
    return AccountFacts(
        account_id="NB-2",
        account_type=account_type,
        view="FULL",
        monthly=[{"month": "2026-12", "in": usual, "out": usual, "count": 2}],
        transfers=list(transfers),
        stolen_received=20000,
        arrived_at=ARRIVED,
    )


CODE_ANSWER = {"status": "AVAILABLE", "evidence_id": "ST-2", "text": "code 4821"}


class FakeModels:
    """Answers every review with one verdict, or fails when it has none."""

    def __init__(self, verdict: Verdict | None, confidence: Confidence = Confidence.HIGH) -> None:
        self.verdict = verdict
        self.confidence = confidence
        self.asked: list[AccountReviewInput] = []

    async def review_account(self, account: AccountReviewInput) -> LLMResult[AccountReview]:
        self.asked.append(account)
        if self.verdict is None:
            raise LLMUnavailableError("down")
        return LLMResult(
            output=AccountReview(
                verdict=self.verdict,
                confidence=self.confidence,
                reason="Because.",
                evidence_ids=["TX-9"],
                innocent_explanation="None found.",
            ),
            calls=[CALL],
        )


@pytest.fixture
async def case(database: Database) -> Case:
    async with database.sessions.begin() as session:
        run = Run(city_run_id="R-1")
        session.add(run)
        await session.flush()
        case = Case(
            run_id=run.id, city_case_id="K-1", kind="THEFT", state="INVESTIGATING",
            caller_bank="NEON", customer_id="C-1", customer_name="A", customer_accounts=["NB-1"],
            language="ENGLISH", summary="Money was stolen.", opened_at=ARRIVED,
        )  # fmt: skip
        session.add(case)
    return case


async def judge(database: Database, case: Case, models: FakeModels, account: AccountFacts):
    flow = MoneyFlow(run_id=case.run_id, case_id=case.id, account_id="NB-2", bank="NEON",
                     received=20000, left=20000, arrived_at=ARRIVED, traces=["TX-9"],
                     role="RECEIVER")  # fmt: skip
    return await judge_account(Services(database.sessions, None, models), case, flow, account)


async def test_clear_signals_freeze_at_once_without_asking(database, case):
    models = FakeModels(None)
    judgement = await judge(database, case, models, facts(STOLEN, CASHED_OUT))
    assert (judgement.verdict, judgement.freeze, judgement.unsure) == (
        Verdict.INVOLVED, True, False,
    )  # fmt: skip
    assert models.asked == []


async def test_a_sale_in_an_honest_shop_is_never_frozen(database, case):
    models = FakeModels(Verdict.INVOLVED)
    shop = facts(STOLEN, account_type="BUSINESS", usual=60000)
    judgement = await judge(database, case, models, shop)
    assert (judgement.verdict, judgement.freeze) == (Verdict.INNOCENT, False)
    assert models.asked == []


async def test_an_agent_who_passes_money_on_is_weighed_by_the_models(database, case):
    models = FakeModels(Verdict.INNOCENT)
    agent = facts(STOLEN, CASHED_OUT, account_type="AGENT")
    judgement = await judge(database, case, models, agent)
    assert (judgement.verdict, judgement.freeze) == (Verdict.INNOCENT, False)
    assert len(models.asked) == 1


async def test_money_from_someone_they_know_is_weighed_by_the_models(database, case):
    models = FakeModels(Verdict.INNOCENT)
    earlier = transfer("TX-1", "2026-12-20T15:03", "IN", 4000, "NB-1")
    judgement = await judge(database, case, models, facts(STOLEN, CASHED_OUT, earlier))
    assert (judgement.verdict, judgement.freeze) == (Verdict.INNOCENT, False)
    assert len(models.asked) == 1


@pytest.mark.parametrize(
    ("verdict", "confidence", "freeze", "unsure"),
    [
        (Verdict.INVOLVED, Confidence.HIGH, True, False),
        (Verdict.INVOLVED, Confidence.MEDIUM, True, True),
        (Verdict.UNCLEAR, Confidence.LOW, True, True),
        (Verdict.INNOCENT, Confidence.HIGH, False, False),
    ],
)
async def test_the_models_settle_an_unclear_account(
    database, case, verdict, confidence, freeze, unsure
):
    judgement = await judge(database, case, FakeModels(verdict, confidence), facts(STOLEN))
    assert (judgement.verdict, judgement.freeze, judgement.unsure) == (verdict, freeze, unsure)
    assert judgement.decided_by == "CODE_AND_LLM"


async def test_money_already_leaving_is_frozen_even_when_unsure(database, case):
    account = facts(STOLEN, A_LITTLE_LEFT)
    judgement = await judge(database, case, FakeModels(Verdict.UNCLEAR, Confidence.LOW), account)
    assert (judgement.verdict, judgement.freeze, judgement.unsure) == (Verdict.UNCLEAR, True, True)


async def test_doubt_is_not_enough_when_the_account_knows_the_sender(database, case):
    earlier = transfer("TX-1", "2026-12-20T15:03", "IN", 4000, "NB-1")
    models = FakeModels(Verdict.UNCLEAR, Confidence.LOW)
    judgement = await judge(database, case, models, facts(STOLEN, earlier))
    assert (judgement.verdict, judgement.freeze) == (Verdict.UNCLEAR, False)


async def test_the_models_are_asked_again_only_when_the_facts_change(database, case):
    models = FakeModels(Verdict.UNCLEAR, Confidence.LOW)
    first = await judge(database, case, models, facts(STOLEN))
    again = await judge(database, case, models, facts(STOLEN))
    assert first == again
    assert len(models.asked) == 1
    await judge(database, case, models, facts(STOLEN, A_LITTLE_LEFT))
    assert len(models.asked) == 2


async def test_the_callers_explanation_gets_a_new_look(database, case):
    models = FakeModels(Verdict.UNCLEAR, Confidence.LOW)
    await judge(database, case, models, facts(STOLEN))
    answer = {"status": "AVAILABLE", "evidence_id": "ST-1", "text": "The SMS was fake"}
    async with database.sessions.begin() as session:
        for info, result in (("HOW_IT_HAPPENED", answer), ("ONE_TIME_CODE", CODE_ANSWER)):
            session.add(
                Action(
                    run_id=case.run_id,
                    case_id=case.id,
                    type="ASK_CALLER",
                    body={"info": info},
                    idempotency_key=info,
                    status="DONE",
                    result=result,
                    created_at=ARRIVED,
                )  # fmt: skip
            )
    await judge(database, case, models, facts(STOLEN))
    assert len(models.asked) == 2
    assert "The SMS was fake" in models.asked[1].model_dump_json()
    assert "4821" not in models.asked[1].model_dump_json()


async def test_without_models_doubt_is_enough_to_freeze_and_they_are_asked_again(database, case):
    models = FakeModels(None)
    judgement = await judge(database, case, models, facts(STOLEN))
    assert (judgement.verdict, judgement.freeze, judgement.decided_by) == (
        Verdict.UNCLEAR, True, "FALLBACK",
    )  # fmt: skip
    await judge(database, case, models, facts(STOLEN))
    assert len(models.asked) == 2


async def test_the_same_decision_is_recorded_once(database, case):
    flow = MoneyFlow(account_id="NB-2", traces=["TX-9"])
    services = Services(database.sessions, None, FakeModels(None))
    for reason in ("Too little", "Too little", "The money is leaving"):
        judgement = Judgement(Verdict.UNCLEAR, False, True, reason, [], evidence_ids=["ST-1"])
        await record_decision(services, case, flow, judgement)
    async with database.sessions() as session:
        decisions = (await session.scalars(select(Decision).order_by(Decision.at))).all()
    assert [decision.reason for decision in decisions] == ["Too little", "The money is leaving"]
    assert decisions[0].evidence == ["TX-9", "ST-1"]


async def test_an_account_is_not_judged_again_once_its_money_is_covered(database, case):
    freeze = {"type": "REQUEST_FREEZE", "account_id": "NB-2", "amount": 20000}
    async with database.sessions.begin() as session:
        session.add(
            MoneyFlow(
                run_id=case.run_id, case_id=case.id, account_id="NB-2", bank="NEON",
                received=20000, left=20000, arrived_at=ARRIVED, traces=["TX-9"], role="RECEIVER",
            )
        )  # fmt: skip
        session.add(
            Action(
                run_id=case.run_id, case_id=case.id, type="REQUEST_FREEZE", body=freeze,
                idempotency_key="freeze", status="SENT", created_at=ARRIVED,
            )
        )  # fmt: skip
    models = FakeModels(Verdict.UNCLEAR)
    # Judging would need the city for the account's record, and there is none here.
    await continue_case(Services(database.sessions, None, models), case.id, ARRIVED)
    assert models.asked == []
