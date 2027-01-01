"""Decides whether an account took part, and whether its stolen money should be frozen.

Code decides the clear cases at once. When the signals leave doubt, two models weigh the facts.
"""

from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import select

from app.db.models import Action, Case, MoneyFlow
from app.engine.handlers import Services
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
    Signal,
    Verdict,
)
from app.llm.fallback import FallbackLLMService


@dataclass(frozen=True)
class Judgement:
    verdict: Verdict
    freeze: bool
    unsure: bool
    reason: str
    signals: list[Signal]
    decided_by: str = "CODE"
    evidence_ids: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class Opinion:
    """What the models think of an account."""

    verdict: Verdict
    unsure: bool
    reason: str
    decided_by: str
    evidence_ids: list[str]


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
    if innocent and suspicious < 2:
        reason = f"Not frozen: {innocent}"
        return Judgement(Verdict.INNOCENT, False, False, reason, account.signals)
    if suspicious >= 2 and innocent is None and not _may_be_ordinary(account):
        names = ", ".join(s.name for s in signals if s.direction == "SUSPICIOUS")
        reason = f"Independent signals: {names}"
        return Judgement(Verdict.INVOLVED, True, False, reason, account.signals)

    opinion = await _opinion(services, case, account, tuple(statements))
    about_to_leave = suspicious >= 1 and innocent is None and _money_moved_on(facts)
    freeze = opinion.verdict is Verdict.INVOLVED or (
        opinion.verdict is Verdict.UNCLEAR and about_to_leave
    )
    # When no model can weigh the account, freeze a traced theft that already looks suspicious.
    if not freeze and opinion.decided_by == "FALLBACK" and suspicious >= 1 and innocent is None:
        freeze = True
    return Judgement(
        opinion.verdict,
        freeze,
        opinion.unsure,
        opinion.reason,
        account.signals,
        opinion.decided_by,
        opinion.evidence_ids,
    )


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
    question = (case.id, account.account_id, signals, statement_ids)
    if question in _opinions:
        return _opinions[question]
    try:
        result = await services.llm.review_account(account)
    except LLMUnavailableError:
        result = await FallbackLLMService().review_account(account)
    review = result.output
    opinion = Opinion(
        verdict=review.verdict,
        unsure=review.confidence is not Confidence.HIGH,
        reason=_explain(review),
        decided_by="CODE_AND_LLM" if result.calls else "FALLBACK",
        evidence_ids=review.evidence_ids,
    )
    if result.calls:
        _opinions[question] = opinion
    return opinion


def _explain(review: AccountReview) -> str:
    parts = [review.reason, f"Innocent explanation considered: {review.innocent_explanation}"]
    if review.missing:
        parts.append(f"Still unknown: {'; '.join(review.missing)}")
    return " ".join(parts)
