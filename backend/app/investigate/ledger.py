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
