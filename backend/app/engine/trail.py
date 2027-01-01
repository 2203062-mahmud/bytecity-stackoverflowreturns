"""Follows the money of a case through the banks, and keeps where it is now."""

import asyncio
from collections import Counter

from sqlalchemy import delete, select

from app.db.models import Case, Freeze, MoneyFlow, SeenTransfer
from app.engine.handlers import Services
from app.engine.lookups import city_run_of, look_up_transfers
from app.investigate.ledger import Holding, Hop, trace


async def stolen_transfers(services: Services, case: Case) -> list[SeenTransfer]:
    """The bank's records of the theft, oldest first. An id that a caller claims may not exist."""
    refs = [ref for ref in (case.transfer_ref, *case.more_transfers) if ref]
    async with services.sessions() as session:
        found = await session.scalars(
            select(SeenTransfer)
            .where(SeenTransfer.run_id == case.run_id, SeenTransfer.ref.in_(refs))
            .order_by(SeenTransfer.at)
        )
        return list(found)


async def refresh_trail(services: Services, case: Case) -> None:
    """Look again, because stolen money can leave while a freeze is on its way."""
    thefts = await stolen_transfers(services, case)
    if not thefts:
        return
    holdings = await _follow(services, case, thefts)
    victims = {theft.from_account for theft in thefts}
    async with services.sessions.begin() as session:
        await session.execute(delete(MoneyFlow).where(MoneyFlow.case_id == case.id))
        session.add_all(
            _flow(case, holding)
            for holding in holdings.values()
            if holding.account_id not in victims
        )


async def _follow(services: Services, case: Case, thefts: list[SeenTransfer]) -> dict[str, Holding]:
    """Trace the money, looking up only the accounts that stolen money reached."""
    city_run = await city_run_of(services, case.run_id)
    claimed = await _claimed_by_other_cases(services, case)
    frozen = await _frozen_by_this_case(services, case)
    starts = [Hop(t.ref, t.at, t.amount, t.amount, t.to_account, t.to_bank) for t in thefts]
    outgoing: dict[str, list[dict]] = {}
    while True:
        holdings = trace(starts, outgoing, claimed, frozen)
        unread = [account for account in holdings if account not in outgoing]
        if not unread:
            return holdings
        found = await asyncio.gather(
            *(look_up_transfers(services, case.run_id, city_run, account) for account in unread)
        )
        for account, rows in zip(unread, found, strict=True):
            outgoing[account] = sorted(rows, key=lambda t: t["at"])


async def _frozen_by_this_case(services: Services, case: Case) -> Counter[str]:
    """What the banks hold for this case in each account."""
    async with services.sessions() as session:
        freezes = await session.scalars(
            select(Freeze).where(
                Freeze.case_id == case.id, Freeze.status.in_(["ACTIVE", "UNDER_REVIEW"])
            )
        )
        frozen: Counter[str] = Counter()
        for freeze in freezes:
            frozen[freeze.account_id] += freeze.amount
        return frozen


async def _claimed_by_other_cases(services: Services, case: Case) -> Counter[str]:
    """How much of each transfer already counts as another victim's money."""
    async with services.sessions() as session:
        flows = await session.scalars(
            select(MoneyFlow).where(MoneyFlow.run_id == case.run_id, MoneyFlow.case_id != case.id)
        )
        claimed: Counter[str] = Counter()
        for flow in flows:
            for hop in flow.sent_on:
                claimed[hop["ref"]] += hop["stolen_part"]
        return claimed


def _flow(case: Case, holding: Holding) -> MoneyFlow:
    return MoneyFlow(
        run_id=case.run_id,
        case_id=case.id,
        account_id=holding.account_id,
        bank=holding.bank,
        received=holding.received,
        left=holding.left_here,
        arrived_at=holding.arrived_at,
        traces=holding.traces,
        sent_on=[
            {
                "ref": hop.ref,
                "at": hop.at.isoformat(),
                "amount": hop.amount,
                "stolen_part": hop.stolen_part,
                "to_account": hop.to_account,
                "to_bank": hop.to_bank,
            }
            for hop in holding.hops
        ],
        role="RECEIVER" if holding.left_here else "PASS_THROUGH",
    )
