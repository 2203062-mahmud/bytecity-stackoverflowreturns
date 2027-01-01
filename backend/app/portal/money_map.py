"""Draws where the stolen money went, from the transfers that the engine followed."""

from sqlalchemy import select

from app.db.models import Case, Decision, Freeze, MoneyFlow, SeenTransfer
from app.llm.contract import Verdict
from app.portal.visibility import Viewer, stamp

HELD = {"ACTIVE", "UNDER_REVIEW"}


async def build_money_map(session, case: Case, viewer: Viewer) -> dict:
    flows = list(
        await session.scalars(
            select(MoneyFlow).where(MoneyFlow.case_id == case.id).order_by(MoneyFlow.arrived_at)
        )
    )
    thefts = await _thefts(session, case)
    frozen = await _frozen(session, case, flows)
    honest = await _honest_accounts(session, case)
    edges = [
        _edge(t.from_account, t.to_account, t.ref, stamp(t.at), t.amount, t.amount) for t in thefts
    ] + [
        _edge(
            flow.account_id,
            "cash" if hop["to_account"] in {"CASH", "UNKNOWN"} else hop["to_account"],
            hop["ref"],
            hop["at"],
            hop["amount"],
            hop["stolen_part"],
        )
        for flow in flows
        for hop in flow.sent_on
    ]
    nodes = {
        theft.from_account: _node(viewer, theft.from_account, theft.from_bank, "VICTIM")
        for theft in thefts
    }
    for flow in flows:
        role = "MERCHANT" if flow.account_id in honest else flow.role
        node = _node(viewer, flow.account_id, flow.bank, role)
        nodes[flow.account_id] = node | {
            "stolen_left": flow.left,
            "frozen": frozen.get(flow.account_id, 0),
        }
    for end in {end for edge in edges for end in (edge["from"], edge["to"])} - set(nodes):
        cash = {"label": "Cash", "bank": None, "role": "CASH", "stolen_left": 0, "frozen": 0}
        nodes[end] = cash if end == "cash" else _node(viewer, end, None, "RECEIVER")
    return {**_with_short_ids(nodes, edges), "totals": _totals(case, flows, frozen, honest)}


async def _thefts(session, case: Case) -> list[SeenTransfer]:
    refs = [ref for ref in [case.transfer_ref, *case.more_transfers] if ref]
    found = [await session.get(SeenTransfer, (case.run_id, ref)) for ref in refs]
    return [transfer for transfer in found if transfer]


async def _frozen(session, case: Case, flows: list[MoneyFlow]) -> dict[str, int]:
    """Frozen money on each account. Never more than the stolen money that is there."""
    frozen: dict[str, int] = {}
    for freeze in await session.scalars(select(Freeze).where(Freeze.case_id == case.id)):
        if freeze.status in HELD:
            frozen[freeze.account_id] = frozen.get(freeze.account_id, 0) + freeze.amount
    left = {flow.account_id: flow.left for flow in flows}
    return {id: min(amount, left.get(id, 0)) for id, amount in frozen.items()}


async def _honest_accounts(session, case: Case) -> set[str]:
    """Accounts whose latest verdict is INNOCENT. We must not freeze the money there."""
    decisions = await session.scalars(
        select(Decision).where(Decision.case_id == case.id).order_by(Decision.at)
    )
    latest = {decision.account_id: decision.verdict for decision in decisions}
    return {account for account, verdict in latest.items() if verdict == Verdict.INNOCENT}


def _totals(
    case: Case, flows: list[MoneyFlow], frozen: dict[str, int], honest: set[str]
) -> dict[str, int]:
    loose = {flow.account_id: flow.left - frozen.get(flow.account_id, 0) for flow in flows}
    at_merchants = sum(left for account, left in loose.items() if account in honest)
    not_frozen = sum(loose.values()) - at_merchants
    total_frozen = sum(frozen.values())
    return {
        "stolen": case.amount_stolen,
        "frozen": total_frozen,
        "cashed_out": max(case.amount_stolen - total_frozen - at_merchants - not_frozen, 0),
        "at_merchants": at_merchants,
        "not_frozen": not_frozen,
    }


def _node(viewer: Viewer, account: str, bank: str | None, role: str) -> dict:
    label = viewer.account(account)
    return {"label": label, "bank": bank, "role": role, "stolen_left": 0, "frozen": 0}


def _edge(payer: str, payee: str, ref: str, at: str, amount: int, stolen_part: int) -> dict:
    return {
        "from": payer,
        "to": payee,
        "transfer": ref,
        "at": at,
        "amount": amount,
        "stolen_part": stolen_part,
    }


def _with_short_ids(nodes: dict[str, dict], edges: list[dict]) -> dict:
    """Name nodes `n1`, `n2`, …, because an account id may be hidden from this viewer."""
    accounts = [account for account in nodes if account != "cash"]
    short = {account: f"n{number}" for number, account in enumerate(accounts, 1)} | {"cash": "cash"}
    return {
        "nodes": [{"id": short[account], **node} for account, node in nodes.items()],
        "edges": [e | {"from": short[e["from"]], "to": short[e["to"]]} for e in edges],
    }
