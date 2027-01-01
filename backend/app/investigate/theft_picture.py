"""Does the whole case look like a theft? Facts about the victim's account and the money's path.

These describe the case, not one receiving account, so code never freezes on them alone. The
models weigh them, and the officer sees them on the timeline.
"""

from datetime import datetime, timedelta

from app.llm.contract import Signal, SignalDirection

# A thief spreads the money or takes it out as cash within minutes, before anyone can react.
QUICKLY = timedelta(minutes=30)
SIM_CHANGE = timedelta(hours=72)
ABOVE_USUAL = 3  # Times the victim's usual monthly spending


def trail_signals(flows: list, stolen_at: datetime) -> list[Signal]:
    """`flows` are the accounts that stolen money reached, without the victim's own."""
    found: list[Signal] = []
    reached_soon = [flow for flow in flows if flow.arrived_at - stolen_at <= QUICKLY]
    if len(reached_soon) >= 2:
        found.append(
            _suspicious(
                "MONEY_SPREAD",
                f"The stolen money reached {len(reached_soon)} accounts within "
                f"{_minutes(QUICKLY)} minutes",
            )
        )
    cashed = sum(
        hop["stolen_part"]
        for flow in flows
        for hop in flow.sent_on
        if _is_cash(hop) and datetime.fromisoformat(hop["at"]) - stolen_at <= QUICKLY
    )
    if cashed:
        found.append(
            _suspicious(
                "CASHED_OUT_FAST",
                f"{cashed} Tk of it was taken out as cash within {_minutes(QUICKLY)} minutes",
            )
        )
    if len(flows) == 1 and not flows[0].sent_on and flows[0].left == flows[0].received:
        found.append(
            Signal(
                name="MONEY_STILL_THERE",
                direction=SignalDirection.INNOCENT,
                detail="All of the money is still in the one account it was paid to",
            )
        )
    return found


def victim_signals(account: dict, transfers: list[dict], thefts: list) -> list[Signal]:
    """`thefts` are the stolen transfers out of the victim's account, oldest first."""
    if not thefts:
        return []
    found: list[Signal] = []
    first = thefts[0].at
    if account.get("sim_changed"):
        changed = datetime.fromisoformat(account["sim_changed"])
        if timedelta(0) <= first - changed <= SIM_CHANGE:
            hours = int((first - changed).total_seconds() // 3600)
            found.append(
                _suspicious(
                    "VICTIM_SIM_CHANGED",
                    f"The victim's SIM was changed {hours} hours before the money left, "
                    "a sign that someone took over the account",
                )
            )

    taken = sum(theft.amount for theft in thefts)
    past = [m for m in account.get("monthly") or [] if m["month"] < first.strftime("%Y-%m")]
    if past:
        usual = sum(m["out"] for m in past) / len(past)
        if taken >= max(usual, 1) * ABOVE_USUAL:
            found.append(
                _suspicious(
                    "VICTIM_SENT_MORE_THAN_USUAL",
                    f"{taken} Tk left at once. The victim usually sends {round(usual)} Tk in a "
                    "whole month",
                )
            )

    paid_before = _paid_before(transfers, thefts)
    if paid_before:
        found.append(
            Signal(
                name="VICTIM_PAID_BEFORE",
                direction=SignalDirection.INNOCENT,
                detail=f"The victim had paid {', '.join(sorted(paid_before))} before, so this "
                "may be an ordinary payment",
            )
        )
    elif _can_tell_for_every_recipient(transfers, thefts):
        found.append(
            _suspicious(
                "VICTIM_NEW_RECIPIENTS",
                "Every stolen transfer went to an account the victim had never paid before",
            )
        )
    return found


def _paid_before(transfers: list[dict], thefts: list) -> set[str]:
    first = thefts[0].at
    earlier = {
        t.get("other")
        for t in transfers
        if t["dir"] == "OUT" and datetime.fromisoformat(t["at"]) < first
    }
    stolen = {theft.ref for theft in thefts}
    flagged = {
        t.get("other") or t["ref"]
        for t in transfers
        if t["ref"] in stolen and t.get("dealt_before")
    }
    return flagged | {theft.to_account for theft in thefts if theft.to_account in earlier}


def _can_tell_for_every_recipient(transfers: list[dict], thefts: list) -> bool:
    """A bank that isn't connected may not say who was paid before. Then we can't tell."""
    rows = {t["ref"]: t for t in transfers}
    return all(
        theft.ref in rows and ("other" in rows[theft.ref] or "dealt_before" in rows[theft.ref])
        for theft in thefts
    )


def _is_cash(hop: dict) -> bool:
    return hop["to_account"] == "CASH" or hop["to_bank"] == "CASH"


def _suspicious(name: str, detail: str) -> Signal:
    return Signal(name=name, direction=SignalDirection.SUSPICIOUS, detail=detail)


def _minutes(span: timedelta) -> int:
    return int(span.total_seconds() // 60)
