"""Follows stolen money. The traced amount never exceeds the amount that was stolen."""

from dataclasses import dataclass, field
from datetime import datetime

# Money that went here can't be followed or frozen.
NO_TRAIL = {"CASH", "UNKNOWN"}


@dataclass
class Hop:
    ref: str
    at: datetime
    amount: int
    stolen_part: int
    from_account: str
    to_account: str
    to_bank: str

    def as_record(self) -> dict:
        """What the money map needs. The sender is the account that keeps the record."""
        return {
            "ref": self.ref,
            "at": self.at.isoformat(),
            "amount": self.amount,
            "stolen_part": self.stolen_part,
            "to_account": self.to_account,
            "to_bank": self.to_bank,
        }


@dataclass
class Holding:
    account_id: str
    bank: str
    received: int = 0
    left_here: int = 0
    arrived_at: datetime | None = None
    traces: list[str] = field(default_factory=list)
    outgoing: list[Hop] = field(default_factory=list)


def trace(
    start_account: str,
    start_bank: str,
    stolen: int,
    arrived_at: datetime,
    first_trace: str,
    outgoing: dict[str, list[dict]],
) -> dict[str, Holding]:
    """`outgoing[account]` is that account's transfers after the money arrived, oldest first."""
    if start_account in NO_TRAIL:
        return {}
    holdings: dict[str, Holding] = {
        start_account: Holding(start_account, start_bank, stolen, stolen, arrived_at, [first_trace])
    }
    queue = [start_account]
    seen = {start_account}
    while queue:
        account = queue.pop(0)
        holding = holdings[account]
        remaining = holding.left_here
        for transfer in outgoing.get(account, []):
            if remaining <= 0:
                break
            if transfer["dir"] != "OUT":
                continue
            if datetime.fromisoformat(transfer["at"]) < holding.arrived_at:
                continue
            stolen_part = min(transfer["amount"], remaining)
            remaining -= stolen_part
            destination = transfer.get("other") or "UNKNOWN"
            bank = transfer["other_bank"]
            hop = Hop(
                transfer["ref"],
                datetime.fromisoformat(transfer["at"]),
                transfer["amount"],
                stolen_part,
                account,
                destination,
                bank,
            )
            holding.outgoing.append(hop)
            if destination in NO_TRAIL or bank == "CASH":
                continue
            reached = holdings.get(destination)
            if reached is None:
                reached = Holding(destination, bank, arrived_at=hop.at)
                holdings[destination] = reached
            reached.received += stolen_part
            reached.left_here += stolen_part
            reached.traces.append(transfer["ref"])
            if reached.arrived_at is None or hop.at < reached.arrived_at:
                reached.arrived_at = hop.at
            if destination not in seen:
                seen.add(destination)
                queue.append(destination)
        holding.left_here = remaining
    return holdings


def merge_holdings(parts: list[dict[str, Holding]]) -> dict[str, Holding]:
    """Join the trails of several stolen transfers from the same victim."""
    merged: dict[str, Holding] = {}
    for holdings in parts:
        for account, holding in holdings.items():
            current = merged.get(account)
            if current is None:
                merged[account] = Holding(
                    holding.account_id,
                    holding.bank,
                    holding.received,
                    holding.left_here,
                    holding.arrived_at,
                    list(holding.traces),
                    list(holding.outgoing),
                )
                continue
            current.received += holding.received
            current.left_here += holding.left_here
            current.traces.extend(holding.traces)
            current.outgoing.extend(holding.outgoing)
            if holding.arrived_at and (
                current.arrived_at is None or holding.arrived_at < current.arrived_at
            ):
                current.arrived_at = holding.arrived_at
    return merged


def share_remaining(
    arrived_at: datetime,
    received: int,
    others: list[tuple[datetime, int]],
    outgoing: list[dict],
) -> int:
    """How much of this case's stolen money is still here when other victims share the account.

    First money in is treated as first money out, across every case on the account.
    """
    extra = ((at, index + 1, amount) for index, (at, amount) in enumerate(others))
    inflows = [(arrived_at, 0, received), *extra]
    inflows.sort(key=lambda item: (item[0], item[1]))
    left = {index: amount for _, index, amount in inflows}
    earliest = inflows[0][0]
    for transfer in outgoing:
        if transfer.get("dir") != "OUT":
            continue
        at = datetime.fromisoformat(transfer["at"])
        if at < earliest:
            continue
        remaining = transfer["amount"]
        for _, index, _ in inflows:
            if remaining <= 0:
                break
            taken = min(left[index], remaining)
            left[index] -= taken
            remaining -= taken
    return left[0]
