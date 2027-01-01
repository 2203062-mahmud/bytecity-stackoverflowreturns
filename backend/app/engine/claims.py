"""Reads transfer ids, amounts and times from what a caller wrote. They are claims, not facts."""

import re
from dataclasses import dataclass
from datetime import datetime

from app.llm.checks import normalise

TRANSFER_ID = re.compile(r"\bTX[\s-]*(\d+)")
AMOUNT = re.compile(r"(?<![\w-])(\d+(?:\.\d+)?)\s*(HAJAR|THOUSAND|K\b|LAKH|LAC|হাজার|লাখ|লক্ষ)?")
UNITS = {
    "HAJAR": 1_000,
    "THOUSAND": 1_000,
    "K": 1_000,
    "হাজার": 1_000,
    "LAKH": 100_000,
    "LAC": 100_000,
    "লাখ": 100_000,
    "লক্ষ": 100_000,
}
SMALLEST_AMOUNT = 100  # Smaller numbers are usually times and dates.
CLOCK_TIME = re.compile(r"(?<![\d:])(\d{1,2})(?::([0-5]\d))?(?::[0-5]\d)?(?![\d:])\s*([AP]\.?M\b)?")
HALF_DAY = 12 * 60  # Minutes


def transfer_ids(text: str) -> list[str]:
    """People write `TX-12`, `tx 12` or `TX১২` for the same id."""
    return list(dict.fromkeys(f"TX-{number}" for number in TRANSFER_ID.findall(normalise(text))))


def amounts(text: str) -> set[int]:
    """Whole Taka. `85 hajar`, `85,000` and `৮৫০০০` are the same amount."""
    found = {
        round(float(number) * UNITS.get(unit, 1))
        for number, unit in AMOUNT.findall(normalise(text))
    }
    return {amount for amount in found if amount >= SMALLEST_AMOUNT}


@dataclass(frozen=True)
class ClockTime:
    """A time of day that a caller named. "11:03" alone can mean the morning or the evening."""

    minute: int  # Since midnight
    half_known: bool

    def minutes_from(self, at: datetime) -> int:
        """How far this is from a moment in city time, whatever the day."""
        cycle = 2 * HALF_DAY if self.half_known else HALF_DAY
        apart = abs(at.hour * 60 + at.minute - self.minute) % cycle
        return min(apart, cycle - apart)


def clock_times(text: str) -> list[ClockTime]:
    """`23:03`, `11:03 pm`, `11 PM` and `১১:০৩`. A bare number is not a time."""
    found = []
    for hour, minute, half in CLOCK_TIME.findall(normalise(text)):
        hours = int(hour)
        if not (minute or half) or hours > (12 if half else 23):
            continue
        if half:
            hours = hours % 12 + (12 if half.startswith("P") else 0)
        half_known = bool(half) or hours > 12 or hours == 0
        found.append(ClockTime(hours * 60 + int(minute or 0), half_known))
    return found
