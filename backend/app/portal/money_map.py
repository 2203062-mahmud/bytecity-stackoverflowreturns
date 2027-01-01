"""Draws where the stolen money of a case went, from the transfers that we traced."""

from collections.abc import Callable

from app.db.models import Freeze, MoneyFlow, SeenTransfer

CASH = "CASH"
UNKNOWN = "UNKNOWN"  # A bank that isn't connected doesn't say which account it paid.
HOLDING = {"ACTIVE", "UNDER_REVIEW"}  # Until a review ends, the money is still locked.


def draw_money_map(
    theft: SeenTransfer | None,
    flows: list[MoneyFlow],
    freezes: list[Freeze],
    honest_shops: set[str],
    label: Callable[[str, str | None], str],
) -> dict:
    """`label` hides the accounts that the viewer may not see."""
    if theft is None:
        return {"nodes": [], "edges": [], "totals": _totals(0, [], 0)}
    held: dict[str, int] = {}
    for freeze in freezes:
        if freeze.status in HOLDING:
            held[freeze.account_id] = held.get(freeze.account_id, 0) + freeze.amount

    nodes: dict[str, dict] = {}

    def stop(account: str, bank: str | None, role: str) -> dict:
        """Ids are made up, because the real ones would name accounts of other banks."""
        if CASH in (account, bank):
            account, bank, role = CASH, None, CASH
        key = f"{UNKNOWN} {bank}" if account == UNKNOWN else account
        return nodes.setdefault(
            key,
            {
                "id": "cash" if role == CASH else f"n{len(nodes) + 1}",
                "label": label(account, bank),
                "bank": bank,
                "role": role,
                "stolen_left": 0,
                "frozen": 0,
            },
        )

    victim = stop(theft.from_account, theft.from_bank, "VICTIM")
    for flow in flows:
        node = stop(flow.account_id, flow.bank, _role(flow, honest_shops))
        node["stolen_left"] = flow.left
        node["frozen"] = min(held.get(flow.account_id, 0), flow.left)

    first = {
        "ref": theft.ref,
        "at": theft.at.isoformat(),
        "amount": theft.amount,
        "stolen_part": theft.amount,
        "to_account": theft.to_account,
        "to_bank": theft.to_bank,
    }
    hops = [(victim, first)]
    hops += [(nodes[flow.account_id], hop) for flow in flows for hop in flow.sent_on]
    edges = []
    for source, hop in sorted(hops, key=lambda item: item[1]["at"]):
        target = stop(hop["to_account"], hop["to_bank"], "RECEIVER")
        if hop["to_account"] == UNKNOWN and target["role"] != CASH:
            target["stolen_left"] += hop["stolen_part"]
        edges.append(
            {
                "from": source["id"],
                "to": target["id"],
                "transfer": hop["ref"],
                "at": hop["at"],
                "amount": hop["amount"],
                "stolen_part": hop["stolen_part"],
            }
        )
    return {
        "nodes": list(nodes.values()),
        "edges": edges,
        "totals": _totals(theft.amount, list(nodes.values()), cashed_out([theft], flows)),
    }


def cashed_out(thefts: list[SeenTransfer], flows: list[MoneyFlow]) -> int:
    """Stolen money that was taken out, by the thief at once or from an account on the way."""
    at_once = sum(t.amount for t in thefts if CASH in (t.to_account, t.to_bank))
    hops = [hop for flow in flows for hop in flow.sent_on]
    later = sum(h["stolen_part"] for h in hops if CASH in (h["to_account"], h["to_bank"]))
    return at_once + later


def _role(flow: MoneyFlow, honest_shops: set[str]) -> str:
    if flow.sent_on:
        return "RECEIVER" if flow.left else "PASS_THROUGH"
    return "MERCHANT" if flow.account_id in honest_shops else "RECEIVER"


def _totals(stolen: int, nodes: list[dict], cash: int) -> dict:
    def loose(at_shops: bool) -> int:
        return sum(
            node["stolen_left"] - node["frozen"]
            for node in nodes
            if (node["role"] == "MERCHANT") is at_shops
        )

    return {
        "stolen": stolen,
        "frozen": sum(node["frozen"] for node in nodes),
        "cashed_out": cash,
        "at_merchants": loose(at_shops=True),
        "not_frozen": loose(at_shops=False),
    }
