"""A small city for tests: bank records in memory, and every action that we start."""

from datetime import datetime, timedelta
from types import SimpleNamespace

from sqlalchemy import select

from app.city.errors import CityError
from app.db.models import Case, RulePolicyRow, Run, RunStatus
from app.db.session import Database
from app.engine.handlers import HANDLERS, Services
from app.llm.fallback import FallbackLLMService

NOW = datetime.fromisoformat("2027-01-01T23:10:00+06:00")
BANKS = {"BC": "BCB", "DW": "DOEL", "NB": "NEON", "OH": "OHB", "SK": "SKY"}


def bank_of(account: str) -> str:
    return BANKS.get(account[:2], account)


class City:
    def __init__(self) -> None:
        self.transfers: list[dict] = []
        self.accounts: dict[str, dict] = {}
        self.documents: list[dict] = []
        self.actions: list[dict] = []
        self.closed: dict[str, dict] = {}
        self.cases = 0

    def pay(self, ref: str, at: str, amount: int, payer: str, payee: str, memo: str = "") -> None:
        self.transfers.append(
            {
                "ref": ref, "at": f"{at}:00+06:00", "amount": amount, "memo": memo,
                "from_account": payer, "from_bank": bank_of(payer),
                "to_account": payee, "to_bank": bank_of(payee),
            }
        )  # fmt: skip

    def open_account(self, id: str, type: str = "PERSONAL", **fields) -> None:
        self.accounts[id] = {
            "account_id": id, "bank": bank_of(id), "view": "FULL", "type": type,
            "monthly": [{"month": "2026-12", "in": 5000, "out": 5000, "count": 2}],
            "owner": f"Owner of {id}", "balance": 500_000, "freezes": [], **fields,
        }  # fmt: skip

    def sent(self, kind: str) -> list[dict]:
        return [action for action in self.actions if action["type"] == kind]

    # What the backend calls

    async def transfer(self, run: str, ref: str) -> dict:
        for transfer in self.transfers:
            if transfer["ref"] == ref:
                return transfer
        raise CityError(404, "TRANSFER_NOT_FOUND", "…")

    async def account(self, run: str, account: str) -> dict:
        if account not in self.accounts:
            raise CityError(404, "ACCOUNT_NOT_FOUND", "…")
        return self.accounts[account]

    async def account_transfers(self, run: str, account: str) -> list[dict]:
        rows = []
        for t in self.transfers:
            for direction, own, other in (("IN", "to", "from"), ("OUT", "from", "to")):
                if t[f"{own}_account"] == account:
                    rows.append(
                        {
                            "ref": t["ref"], "at": t["at"], "dir": direction,
                            "amount": t["amount"], "memo": t["memo"],
                            "other": t[f"{other}_account"], "other_bank": t[f"{other}_bank"],
                        }
                    )  # fmt: skip
        return sorted(rows, key=lambda row: row["at"], reverse=True)

    async def run_documents(self, run: str) -> list[dict]:
        return self.documents

    async def open_case(self, run: str, messages: list[str]) -> str:
        self.cases += 1
        return f"K-{self.cases}"

    async def add_message(self, run: str, case: str, message: str) -> dict:
        return {}

    async def reply(self, run: str, message: str, text: str) -> dict:
        return {}

    async def start_action(self, run, case, action, *, idempotency_key, priority) -> dict:
        self.actions.append(action)
        return {"action_id": f"A-{len(self.actions)}"}

    async def action(self, run: str, action: str) -> dict:
        return {"result": None}

    async def close_case(self, run: str, case: str, closing: dict) -> dict:
        self.closed[case] = closing
        return {}


class World:
    """One running run. Events go straight to their handlers."""

    def __init__(self, database: Database, llm=None) -> None:
        self.database = database
        self.city = City()
        self.services = Services(database.sessions, self.city, llm or FallbackLLMService())
        self.messages = 0

    async def start(self, *rules: RulePolicyRow) -> None:
        async with self.database.sessions.begin() as session:
            run = Run(
                city_run_id="R-1", status=RunStatus.RUNNING, starts_at=NOW,
                ends_at=NOW + timedelta(hours=1), seconds_per_minute=9,
                clock_at=NOW, clock_real=datetime.now(NOW.tzinfo),
            )  # fmt: skip
            session.add(run)
            await session.flush()
            self.run_id = run.id
            for rule in rules:
                rule.run_id = run.id
                session.add(rule)

    async def happens(self, kind: str, **payload) -> None:
        payload = {"run_id": "R-1", "at": NOW.isoformat(), **payload}
        event = SimpleNamespace(run_id=self.run_id, at=NOW, payload=payload)
        await HANDLERS[kind](self.services, event)

    async def writes(self, text: str, *accounts: str, name: str = "Rahima", ref=None) -> None:
        self.messages += 1
        bank = bank_of(accounts[0])
        await self.happens(
            "MESSAGE", id=f"MSG-{self.messages}", bank=bank, text=text, transfer_ref=ref,
            customer={"id": f"C-{name}", "name": name, "accounts": list(accounts)}, attachments=[],
        )  # fmt: skip

    async def answers(self, kind: str, result: dict, **fields) -> None:
        """The result of the latest action of this kind."""
        number = max(
            n
            for n, action in enumerate(self.city.actions, 1)
            if action["type"] == kind and fields.items() <= action.items()
        )
        await self.happens("ACTION_RESULT", action_id=f"A-{number}", result=result)

    async def cases(self) -> list[Case]:
        async with self.database.sessions() as session:
            return list(await session.scalars(select(Case).order_by(Case.city_case_id)))


def rule(document: str, action: str, evidence: list[str], **fields) -> RulePolicyRow:
    return RulePolicyRow(
        document_id=document, bank=bank_of(document[:2]), action=action, section="1",
        basis=document, required_evidence=evidence, **fields,
    )  # fmt: skip
