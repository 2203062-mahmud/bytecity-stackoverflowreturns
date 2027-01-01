"""Who may see what. Hidden data is removed here, never in the page (docs/api.md, section 8)."""

import re
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.api.errors import ApiError
from app.db.models import Case, MoneyFlow, PortalUser, Run
from app.engine.clock import CITY_TIME, city_clock

BANK_NAMES = {
    "BCB": "Byte City Bank",
    "DOEL": "Doel Wallet",
    "NEON": "Neon Bank",
    "OHB": "Old Harbour Bank",
    "SKY": "Skyline Bank",
}
PREFIXES = {"BC": "BCB", "DW": "DOEL", "NB": "NEON", "ND": "NEON", "OH": "OHB", "SK": "SKY"}
ACCOUNT = re.compile(r"\b(?:BC|DW|NB|ND|OH|SK)-\d+\b")  # Not a document, such as NB-C14


def parse_id(value: str) -> uuid.UUID:
    """An id that can't exist is answered like one that doesn't."""
    try:
        return uuid.UUID(value)
    except ValueError:
        raise ApiError(404, "NOT_FOUND", "There is nothing with this id.") from None


def bank_of(account: str | None) -> str | None:
    return PREFIXES.get(account[:2]) if account else None


def mask(account: str) -> str:
    return account[:3] + "••" + account[-2:] if len(account) > 5 else "••"


class Viewer:
    """What one user may see of one case."""

    def __init__(self, user: PortalUser, view: str) -> None:
        self.bank = user.bank
        self.view = view
        self.is_admin = view == "ADMIN"
        self.hears_the_caller = view != "TRAIL_BANK"

    def owns(self, account: str | None) -> bool:
        return self.is_admin or (account is not None and bank_of(account) == self.bank)

    def account(self, account: str | None) -> str | None:
        return account if account is None or self.owns(account) else mask(account)

    def text(self, text: str | None) -> str | None:
        """Mask other banks' accounts inside a sentence."""
        return ACCOUNT.sub(lambda found: self.account(found.group()), text) if text else text

    def may_read_about(self, account: str | None) -> bool:
        """A bank on the money trail reads only about its own accounts."""
        return self.hears_the_caller or self.owns(account)


async def view_case(session, user: PortalUser, case_id: str) -> tuple[Case, Viewer]:
    case = await session.get(Case, parse_id(case_id))
    viewer = await viewer_of(session, user, case) if case else None
    if viewer is None:
        raise ApiError(404, "NOT_FOUND", "There is no such case.")
    return case, viewer


async def viewer_of(session, user: PortalUser, case: Case) -> Viewer | None:
    """None if this user may not know that the case exists."""
    if user.role == "ADMIN":
        return Viewer(user, "ADMIN")
    if user.bank == case.caller_bank:
        return Viewer(user, "CALLER_BANK")
    on_the_trail = await session.scalar(
        select(MoneyFlow.account_id)
        .where(MoneyFlow.case_id == case.id, MoneyFlow.bank == user.bank)
        .limit(1)
    )
    return Viewer(user, "TRAIL_BANK") if on_the_trail else None


async def latest_run(session, run_id: str | None) -> Run:
    if run_id:
        run = await session.get(Run, parse_id(run_id))
    else:
        run = await session.scalar(select(Run).order_by(Run.created_real.desc()).limit(1))
    if run is None:
        raise ApiError(404, "NOT_FOUND", "There is no run yet.")
    return run


def city_now(run: Run) -> str | None:
    clock = city_clock(run)
    return clock.now(datetime.now(UTC)).isoformat() if clock else None


def stamp(at: datetime | None) -> str | None:
    """City time, as people in the city read it."""
    return at.astimezone(CITY_TIME).isoformat() if at else None


def city_stamp(run: Run, real: datetime) -> str:
    """The city time at a real time. Our own records keep real time, cases run on city time."""
    clock = city_clock(run)
    if clock is None:
        return stamp(real)
    if real < clock.real:  # The clock moved on since. Count back from where it is now.
        minutes = (clock.real - real).total_seconds() / clock.seconds_per_minute
        return stamp(clock.at - timedelta(minutes=minutes))
    return stamp(clock.now(real))
