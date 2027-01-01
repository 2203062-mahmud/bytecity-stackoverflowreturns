"""Decides whether an account took part, and whether its stolen money should be frozen.

Code decides the clear cases at once. When the signals leave doubt, two models weigh the facts.
"""

from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import select

from app.db.models import Action, Case, MoneyFlow
from app.engine.corrections import OfficerCorrection, corrections_like
from app.engine.handlers import Services
from app.engine.llm_cost import with_cost
from app.investigate.review_input import build_review_input
from app.investigate.signals import (
    BUSY_BY_NATURE,
    AccountFacts,
    innocent_explanation,
    signals_for,
    suspicious_count,
)
from app.llm.contract import (
    AccountReview,
    AccountReviewInput,
    Confidence,
    LLMUnavailableError,
    PastCorrection,
    Signal,
    Verdict,
)
from app.llm.fallback import FallbackLLMService

USED_CORRECTION = "An officer's correction of an earlier decision was taken into account."
NO_EXPLANATION = "None found that fits the records"


@dataclass(frozen=True)
class Judgement:
    verdict: Verdict
    freeze: bool
    unsure: bool
    reason: str
    signals: list[Signal]
    decided_by: str = "CODE"
    evidence_ids: list[str] = field(default_factory=list)
    correction_ids: list[str] = field(default_factory=list)
    innocent_explanation: str | None = None


@dataclass(frozen=True)
class Opinion:
    """What the models think of an account."""

    verdict: Verdict
    unsure: bool
    reason: str
    decided_by: str
    evidence_ids: list[str]
    innocent_explanation: str | None


# The same facts are paid for once. After a restart the models are simply asked again.
_opinions: dict[tuple, Opinion] = {}


async def judge_account(
    services: Services, case: Case, flow: MoneyFlow, facts: AccountFacts
) -> Judgement:
    signals = signals_for(facts)
    suspicious = suspicious_count(signals)
    innocent = innocent_explanation(signals, facts.account_type)
    statements = await _caller_statements(services, case)
    account = build_review_input(case.summary, flow.bank, facts, signals, flow.traces, statements)
    clear = None
    if innocent and suspicious < 2:
        reason = f"Not frozen: {innocent}"
        clear = Judgement(
            Verdict.INNOCENT, False, False, reason, account.signals, innocent_explanation=innocent
        )
    elif suspicious >= 2 and innocent is None and not _may_be_ordinary(account):
        names = ", ".join(s.name for s in signals if s.direction == "SUSPICIOUS")
        reason = f"Independent signals: {names}"
        clear = Judgement(
            Verdict.INVOLVED,
            True,
            False,
            reason,
            account.signals,
            innocent_explanation=NO_EXPLANATION,
        )

    corrections = await corrections_like(services, case, flow, facts.account_type, account.signals)
    if clear and all(one.verdict is clear.verdict for one in corrections):
        return clear
    account.corrections = [
        PastCorrection(id=one.id, verdict=one.verdict, reason=one.reason) for one in corrections
    ]
    opinion = await _opinion(services, case, account, tuple(statements))
    decisive = next((one for one in corrections if one.decisive), None)
    if clear and opinion.decided_by == "FALLBACK" and decisive is None:
        return clear  # Without the models, a similar account alone can't overrule the signals.
    about_to_leave = suspicious >= 1 and innocent is None and _money_moved_on(facts)
    freeze = opinion.verdict is Verdict.INVOLVED or (
        opinion.verdict is Verdict.UNCLEAR and _freeze_in_doubt(decisive, about_to_leave)
    )
    reason = f"{opinion.reason} {USED_CORRECTION}" if corrections else opinion.reason
    return Judgement(
        opinion.verdict,
        freeze,
        opinion.unsure,
        reason,
        account.signals,
        opinion.decided_by,
        opinion.evidence_ids,
        [one.id for one in corrections],
        opinion.innocent_explanation or innocent or NO_EXPLANATION,
    )


def _freeze_in_doubt(decisive: OfficerCorrection | None, about_to_leave: bool) -> bool:
    """When we can't tell, the bank's own officer knows the account better than we do."""
    if decisive is None or decisive.verdict is Verdict.UNCLEAR:
        return about_to_leave
    return decisive.verdict is Verdict.INVOLVED


async def _caller_statements(services: Services, case: Case) -> dict[str, str]:
    """How it happened, in the caller's words. Other answers may hold a one-time code."""
    async with services.sessions() as session:
        answers = await session.scalars(
            select(Action.result).where(
                Action.case_id == case.id,
                Action.type == "ASK_CALLER",
                Action.status == "DONE",
                Action.body["info"].astext == "HOW_IT_HAPPENED",
            )
        )
        return {
            answer["evidence_id"]: answer["text"]
            for answer in answers
            if answer and answer.get("evidence_id") and answer.get("text")
        }


def _may_be_ordinary(account: AccountReviewInput) -> bool:
    """Busy accounts, and payments between people who know each other, need a closer look."""
    knows_sender = any(signal.name == "KNOWN_SENDER" for signal in account.signals)
    return knows_sender or account.account_type in BUSY_BY_NATURE


def _money_moved_on(facts: AccountFacts) -> bool:
    return any(
        t["dir"] == "OUT" and datetime.fromisoformat(t["at"]) >= facts.arrived_at
        for t in facts.transfers
    )


async def _opinion(
    services: Services, case: Case, account: AccountReviewInput, statement_ids: tuple[str, ...]
) -> Opinion:
    """Ask the models, unless they have already weighed these signals and statements."""
    signals = tuple((signal.name, signal.detail) for signal in account.signals)
    corrections = tuple(one.id for one in account.corrections)
    question = (case.id, account.account_id, signals, statement_ids, corrections)
    if question in _opinions:
        return _opinions[question]
    try:
        answer = services.llm.review_account(account)
        result = await with_cost(services, answer, run_id=case.run_id, case_id=case.id)
    except LLMUnavailableError:
        result = await FallbackLLMService().review_account(account)
    review = result.output
    opinion = Opinion(
        verdict=review.verdict,
        unsure=review.confidence is not Confidence.HIGH,
        reason=_explain(review),
        decided_by="CODE_AND_LLM" if result.calls else "FALLBACK",
        evidence_ids=review.evidence_ids,
        innocent_explanation=review.innocent_explanation if result.calls else None,
    )
    if result.calls:
        _opinions[question] = opinion
    return opinion


def _explain(review: AccountReview) -> str:
    parts = [review.reason]
    if review.missing:
        parts.append(f"Still unknown: {'; '.join(review.missing)}")
    return " ".join(parts)
