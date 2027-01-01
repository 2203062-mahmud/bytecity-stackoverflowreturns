"""The city clock. City time keeps running between events, so it is calculated."""

from dataclasses import dataclass
from datetime import datetime, timedelta


@dataclass(frozen=True)
class CityClock:
    """`at` is a city time that was reached no later than the real time `real`."""

    at: datetime
    real: datetime
    seconds_per_minute: float
    ends_at: datetime | None = None

    def now(self, real_now: datetime) -> datetime:
        elapsed = max((real_now - self.real).total_seconds(), 0.0)
        city_now = self.at + timedelta(minutes=elapsed / self.seconds_per_minute)
        return min(city_now, self.ends_at) if self.ends_at else city_now

    def observe(self, at: datetime, real: datetime) -> "CityClock":
        """Correct the clock with an event's time.

        An event can arrive late but never early, so it can only move the clock forward.
        """
        if at <= self.now(real):
            return self
        return CityClock(at, real, self.seconds_per_minute, self.ends_at)

    def real_seconds_until(self, at: datetime, real_now: datetime) -> float:
        minutes = (at - self.now(real_now)).total_seconds() / 60
        return max(minutes * self.seconds_per_minute, 0.0)


def city_clock(run) -> CityClock | None:
    """The run's clock, or None before the run has started."""
    if run.clock_at is None or run.clock_real is None or run.seconds_per_minute is None:
        return None
    return CityClock(run.clock_at, run.clock_real, run.seconds_per_minute, run.ends_at)
