"""Finds payments that add up to a claimed amount, when no single payment matches it.

A thief can empty an account in parts, minutes apart. A match is only a potential theft: the
caller must confirm it before we freeze anything.
"""

from datetime import datetime, timedelta
from itertools import combinations

CLOSE = 0.05  # Share of the claimed amount. Callers round, and some money may have stayed.
MOST_PARTS = 8  # More payments in one burst would make too many combinations to trust.


def adding_up(payments: list[dict], amounts: set[int], burst: timedelta) -> list[list[dict]]:
    """Two or more payments within one burst whose total is close to a claimed amount.

    The closest combinations come first.
    """
    found = []
    for group in _bursts(payments, burst):
        for size in range(2, len(group) + 1):
            for parts in combinations(group, size):
                total = sum(part["amount"] for part in parts)
                gap = min((abs(total - amount) / amount for amount in amounts), default=1)
                if gap <= CLOSE:
                    found.append((gap, list(parts)))
    return [parts for _, parts in sorted(found, key=lambda item: item[0])]


def _bursts(payments: list[dict], burst: timedelta) -> list[list[dict]]:
    """Payments close together in time, oldest first, at most `MOST_PARTS` each."""
    groups: list[list[dict]] = []
    for payment in sorted(payments, key=_at):
        if groups and _at(payment) - _at(groups[-1][-1]) <= burst:
            groups[-1].append(payment)
        else:
            groups.append([payment])
    return [group[:MOST_PARTS] for group in groups if len(group) >= 2]


def _at(payment: dict) -> datetime:
    return datetime.fromisoformat(payment["at"])
