"""Follows stolen money. The traced amount never exceeds the amount that was stolen."""

import heapq
from dataclasses import dataclass, field
from datetime import datetime
from itertools import count

# Money that went here can't be followed or frozen.
NO_TRAIL = {"CASH", "UNKNOWN"}


@dataclass(frozen=True)
class Hop:
    """A transfer that moved stolen money. `stolen_part` can be less than its amount."""

    ref: str
    at: datetime
    amount: int
    stolen_part: int
    to_account: str
    to_bank: str


@dataclass
class Holding:
    account_id: str
    bank: str
    arrived_at: datetime
    received: int = 0
    left_here: int = 0
    traces: list[str] = field(default_factory=list)
    hops: list[Hop] = field(default_factory=list)


def trace(
    thefts: list[Hop],
    outgoing: dict[str, list[dict]],
    claimed: dict[str, int] | None = None,
    frozen: dict[str, int] | None = None,
) -> dict[str, Holding]:
    """Play the transfers in the order they happened, because split money can come together again.

    `outgoing[account]` holds that account's transfers. `claimed` is what other cases already
    follow in a transfer, so two victims don't both count the same money as gone. `frozen` is what
    this case holds in each account. It can't leave, so later payments there are other money.
    """
    claimed = claimed or {}
    frozen = frozen or {}
    holdings: dict[str, Holding] = {}
    order = count()  # Transfers of the same minute stay in the order we found them.
    waiting = [(theft.at, next(order), None, theft) for theft in thefts]
    heapq.heapify(waiting)
    while waiting:
        at, _, payer, item = heapq.heappop(waiting)
        hop = item if payer is None else _stolen_hop(holdings[payer], item, claimed, frozen)
        if hop is None:
            continue
        if payer is not None:
            holdings[payer].left_here -= hop.stolen_part
            holdings[payer].hops.append(hop)
        if hop.to_account in NO_TRAIL or hop.to_bank == "CASH":
            continue
        if hop.to_account not in holdings:
            holdings[hop.to_account] = Holding(hop.to_account, hop.to_bank, at)
            for transfer in outgoing.get(hop.to_account, []):
                left_at = datetime.fromisoformat(transfer["at"])
                if transfer["dir"] == "OUT" and left_at >= at:
                    heapq.heappush(waiting, (left_at, next(order), hop.to_account, transfer))
        reached = holdings[hop.to_account]
        reached.received += hop.stolen_part
        reached.left_here += hop.stolen_part
        reached.traces.append(hop.ref)
    return holdings


def _stolen_hop(
    payer: Holding, transfer: dict, claimed: dict[str, int], frozen: dict[str, int]
) -> Hop | None:
    free = transfer["amount"] - claimed.get(transfer["ref"], 0)
    stolen_part = min(free, payer.left_here - frozen.get(payer.account_id, 0))
    if stolen_part <= 0:
        return None
    return Hop(
        ref=transfer["ref"],
        at=datetime.fromisoformat(transfer["at"]),
        amount=transfer["amount"],
        stolen_part=stolen_part,
        to_account=transfer.get("other") or "UNKNOWN",
        to_bank=transfer["other_bank"],
    )
