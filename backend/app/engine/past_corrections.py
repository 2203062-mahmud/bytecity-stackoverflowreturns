"""Finds what bank officers corrected in earlier cases like this one."""

from dataclasses import dataclass

from sqlalchemy import and_, select

from app.db.models import Case, Correction, Decision, MoneyFlow, PortalUser, SeenAccount
from app.engine.handlers import Services
from app.llm.contract import Signal, Verdict
from app.phones import mask_phones

ALIKE = 0.5  # The share of signals that two accounts of the same type must have in common.
MAX_CORRECTIONS = 5


@dataclass(frozen=True)
class OfficerCorrection:
    """`decisive`: about this very account, from an officer of its own bank."""

    id: str
    verdict: Verdict
    reason: str
    decisive: bool


async def corrections_like(
    services: Services, case: Case, flow: MoneyFlow, account_type: str, signals: list[Signal]
) -> list[OfficerCorrection]:
    """Corrections from other cases about this account or a similar one, the closest first."""
    async with services.sessions() as session:
        rows = await session.execute(
            select(Correction, Decision, SeenAccount.record, PortalUser.bank)
            .join(Decision, Decision.id == Correction.decision_id)
            .join(
                SeenAccount,
                and_(
                    SeenAccount.run_id == Decision.run_id,
                    SeenAccount.account_id == Decision.account_id,
                ),
            )
            .join(PortalUser, PortalUser.id == Correction.officer_id)
            .where(
                Correction.case_id != case.id,
                Decision.type == "FREEZE",
                SeenAccount.bank == flow.bank,
            )
            .order_by(Correction.created_real.desc())
        )
        found = rows.all()

    names = {signal.name for signal in signals}
    corrected = set()
    similar = []
    for correction, decision, record, officer_bank in found:
        if correction.decision_id in corrected:
            continue  # The officer changed their mind, and only the newest one counts.
        corrected.add(correction.decision_id)
        same_account = decision.account_id == flow.account_id
        same_type = (record.get("type") or "") == account_type
        if same_account or (same_type and _alike(names, {s["name"] for s in decision.signals})):
            similar.append(
                OfficerCorrection(
                    id=str(correction.id),
                    verdict=Verdict(correction.correct_verdict),
                    reason=mask_phones(correction.reason),
                    decisive=same_account and officer_bank == flow.bank,
                )
            )
    return sorted(similar, key=lambda one: not one.decisive)[:MAX_CORRECTIONS]


def _alike(names: set[str], earlier: set[str]) -> bool:
    return bool(names & earlier) and len(names & earlier) >= ALIKE * len(names | earlier)
